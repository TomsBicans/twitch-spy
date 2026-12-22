from collections.abc import Iterator
import csv
from typing import Any
from os import stat
from pathlib import Path
import threading
from unittest.mock import Mock

import pytest
from mutagen.id3 import ID3, TPE1

from twitch_spy.app import Application
from twitch_spy.database import legacy
from twitch_spy.media_downloader.atomizer import Atom
from twitch_spy.media_downloader.audio_metadata import AudioMetadata
from twitch_spy.media_downloader.constants import CONTENT_MODE, PROCESS_STATUS
from twitch_spy.media_downloader.storage_manager import LibraryManager


def saved_track(index: int, directory: Path) -> Atom:
    atom = Atom(f"https://youtube.com/watch?v={index}", CONTENT_MODE.AUDIO, str(directory))
    atom.update_status(PROCESS_STATUS.FINISHED)
    return atom


def test_server_can_respond_while_library_is_blocked(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    entered = threading.Event()
    release = threading.Event()

    def scan(self: LibraryManager, stop_event: threading.Event) -> Iterator[Atom]:
        entered.set()
        assert release.wait(3)
        yield saved_track(1, tmp_path)

    monkeypatch.setattr(LibraryManager, "iter_atoms", scan)
    application = Application(frontend_dir=tmp_path)
    assert not entered.is_set()
    application.start_library_loading()
    thread = application.library_thread
    try:
        assert entered.wait(1)
        application.start_library_loading()
        assert application.library_thread is thread
        client = application.app.test_client()
        assert client.get("/health").status_code == 200
        page = client.get("/library").json
        assert page["jobs"] == []
        assert page["scan"]["state"] == "loading"
    finally:
        release.set()
        thread.join(3)
        application.job_manager.shutdown()
    assert not thread.is_alive()
    assert application.library_status() == {"state": "complete", "processed": 1, "error": None}
    assert len(client.get("/library").json["jobs"]) == 1


def test_library_batches_survive_failure_without_per_track_broadcasts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    def scan(self: LibraryManager, stop_event: threading.Event) -> Iterator[Atom]:
        for index in range(48):
            yield saved_track(index, tmp_path)
        raise OSError("Unreadable library")

    monkeypatch.setattr(LibraryManager, "iter_atoms", scan)
    application = Application(frontend_dir=tmp_path)
    callback = Mock()
    application.job_manager.job_update_callback = callback
    application.start_library_loading()
    application.library_thread.join(3)
    try:
        assert application.library_status()["state"] == "failed"
        assert application.library_status()["error"]
        assert len(application.job_manager.get_all_jobs()) == 48
        assert application.job_manager.stats.get_stats() == {"finished": 48}
        callback.assert_not_called()
    finally:
        application.job_manager.shutdown()


def test_library_cancels_between_tracks_and_preserves_live_jobs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    application = Application(frontend_dir=tmp_path)
    live = saved_track(0, tmp_path)
    application.job_manager.add_job_to_archive(live)

    def scan(stop_event: threading.Event) -> Iterator[Atom]:
        yield saved_track(0, tmp_path)
        stop_event.set()
        yield saved_track(1, tmp_path)

    monkeypatch.setattr(application.audio_library, "iter_atoms", scan)
    application.start_library_loading()
    application.library_thread.join(3)
    try:
        assert application.library_status()["state"] == "cancelled"
        assert application.job_manager.get_all_jobs() == [live]
    finally:
        application.job_manager.shutdown()


def test_library_indexes_folders_once_and_reads_artwork_only_on_request(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    (tmp_path / "storage").mkdir()
    (tmp_path / "thumbnails").mkdir()
    (tmp_path / "storage/local_storage.txt").write_text("".join(
        f"https://youtube.com/watch?v={index},Track {index}\n" for index in range(100)
    ))
    for index in range(100):
        title = f"Track {index}"
        (tmp_path / f"{title}.mp3").write_bytes(b"audio")
        (tmp_path / "thumbnails" / f"{title}.jpg").write_bytes(b"artwork")
    tags = ID3()
    tags.add(TPE1(encoding=3, text=[" Māra ", "Night Ensemble"]))
    audio_path = tmp_path / "Track 0.mp3"
    frame = bytes.fromhex("fffb9064") + bytes(413)
    audio_path.write_bytes(frame * 20)
    tags.save(audio_path)
    file_times = stat(audio_path)
    index_files = Mock(wraps=legacy.index_files)
    monkeypatch.setattr(legacy, "index_files", index_files)
    reader = Mock(wraps=legacy.read_mp3_metadata)
    monkeypatch.setattr(legacy, "read_mp3_metadata", reader)
    atoms = list(LibraryManager(str(tmp_path)).iter_atoms())
    assert reader.call_count == len(atoms) == 100
    reader.reset_mock()
    atoms = list(LibraryManager(str(tmp_path)).iter_atoms())
    reader.assert_not_called()
    assert len(atoms) == 100
    assert index_files.call_count == 2
    assert all(atom.media_file_os_path and atom.thumbnail_file_os_path for atom in atoms)
    assert all(atom.thumbnail_image_in_base64 is None for atom in atoms)
    application = Application(frontend_dir=tmp_path)
    application.job_manager.restore_jobs(atoms)
    try:
        client = application.app.test_client()
        jobs = client.get("/library").json["jobs"]
        job = jobs[0]
        assert job["artist"] == "Māra, Night Ensemble"
        assert job["duration_seconds"] == pytest.approx(0.52, abs=0.01)
        assert job["added_at"] == getattr(file_times, "st_birthtime", file_times.st_mtime)
        assert jobs[1]["artist"] is None
        assert jobs[1]["duration_seconds"] is None
        assert client.get(job["thumbnail_url"]).data == b"artwork"
        Path(atoms[0].thumbnail_file_os_path).unlink()
        assert client.get(job["thumbnail_url"]).status_code == 404
    finally:
        application.job_manager.shutdown()

def ordered_views(rows: list[dict[str, Any]]) -> Iterator[list[dict[str, Any]]]:
    for query in ("", "māra", "repeat", "video1"):
        for status in ("all", "finished", "failed"):
            matches = [
                row for row in rows
                if status in ("all", row["status"])
                and any(query in (row[key] or "").lower() for key in ("url", "content_name", "artist"))
            ]
            yield matches
            for key in ("added_at", "duration_seconds"):
                for direction in (1, -1):
                    yield sorted(matches, key=lambda row: (
                        row[key] is None, direction * (row[key] or 0)
                    ))


def test_paged_library_matches_legacy_views(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    storage = tmp_path / "storage"
    storage.mkdir()
    expected = []
    metadata = {}
    for status, filename, indices in (
        ("failed", "failed_downloads.txt", range(3)),
        ("finished", "local_storage.txt", range(102, 2, -1)),
    ):
        with (storage / filename).open("w", newline="") as stream:
            for index in indices:
                url = f"https://youtube.com/watch?v=video{index}"
                title = f"Repeat {index % 3}"
                path = tmp_path / f"{index}.mp3"
                path.touch()
                csv.writer(stream).writerow([url, title, path, "None"])
                artist = "Māra" if index % 2 else None
                duration = 10 + index % 5 * 0.0001 if index % 7 else None
                added = 1700000000 + index % 9 * 0.0001 if index % 4 else None
                metadata[str(path)] = AudioMetadata(artist, duration, added)
                expected.append(dict(
                    url=url, content_name=title, artist=artist, status=status,
                    media_file_os_path=str(path), duration_seconds=duration,
                    added_at=added if status == "finished" else None,
                ))

    monkeypatch.setattr(legacy, "read_mp3_metadata", metadata.__getitem__)
    for _ in range(2):
        app = Application(frontend_dir=tmp_path)
        try:
            app.audio_library = LibraryManager(str(tmp_path))
            app.start_library_loading()
            app.library_thread.join(5)
            client = app.app.test_client()
            rows = []
            while True:
                page = client.get(f"/library?offset={len(rows)}").json
                assert page["scan"]["state"] == "complete"
                assert page["total"] == len(expected)
                rows.extend({key: job[key] for key in expected[0]} for job in page["jobs"])
                if page["next_offset"] is None:
                    break
            assert list(ordered_views(rows)) == list(ordered_views(expected))
        finally:
            app.job_manager.shutdown()
        metadata.clear()
