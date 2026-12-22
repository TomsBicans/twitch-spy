from contextlib import closing
from pathlib import Path
import sqlite3
from threading import Event

import pytest

from twitch_spy import config
from twitch_spy.app import Application
from twitch_spy.database import legacy, schema
from twitch_spy.database.connection import LibraryError
from twitch_spy.media_downloader.atomizer import Atom
from twitch_spy.media_downloader.audio_metadata import AudioMetadata
from twitch_spy.media_downloader.constants import CONTENT_MODE
from twitch_spy.media_downloader.storage_manager import LibraryManager, StorageManager


def seed(root: Path, count: int) -> Path:
    storage = root / "storage"
    storage.mkdir()
    source = storage / "local_storage.txt"
    source.write_text("".join(f"url{i},Track {i}\n" for i in range(count)))
    for i in range(count):
        (root / f"Track {i}.mp3").touch()
    return source


def test_resume_with_concurrent_downloads(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = seed(tmp_path, 5)
    (source.parent / "failed_downloads.txt").write_text("retry,Track 4\n")
    stop = Event()
    reads: list[str] = []
    worker = StorageManager(str(tmp_path))

    def read(path: str) -> AudioMetadata:
        reads.append(Path(path).stem)
        if len(reads) == 1:
            assert worker.already_downloaded("url4")
            for url in ("new", "retry", "new"):
                worker.mark_successful_download(
                    Atom(url, CONTENT_MODE.AUDIO, str(tmp_path), artist="Māra, 李",
                         duration_seconds=1.02, added_at=123.456)
                )
        if len(reads) == 3:
            stop.set()
        return AudioMetadata()

    monkeypatch.setattr(legacy, "read_mp3_metadata", read)
    monkeypatch.setattr(legacy, "BATCH_SIZE", 3)
    assert not list(LibraryManager(str(tmp_path)).iter_atoms(stop))
    assert len(reads) == 3
    source.write_text("stale,Ignore\n")
    atoms = LibraryManager(str(tmp_path)).count_atoms()
    assert len(reads) == 6
    assert [a.url for a in atoms] == [*(f"url{i}" for i in range(5)), "new", "retry"]
    assert (atoms[-1].artist, atoms[-1].duration_seconds, atoms[-1].added_at) == (
        "Māra, 李", 1.02, 123.456,
    )
    assert len(LibraryManager(str(tmp_path)).count_atoms()) == 7
    assert len(reads) == 6


def test_wrong_position_blocks_completion(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = seed(tmp_path, 2)
    original = source.read_bytes()
    database = tmp_path / "library.sqlite3"
    reader = legacy.read_mp3_metadata

    def corrupt_position(path: str) -> AudioMetadata:
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("UPDATE tracks SET position = 99 WHERE url = 'url0'")
        return reader(path)

    monkeypatch.setattr(legacy, "read_mp3_metadata", corrupt_position)
    with pytest.raises(LibraryError, match="Import mismatch.*url0"):
        LibraryManager(str(tmp_path)).count_atoms()
    assert source.read_bytes() == original
    with closing(sqlite3.connect(database)) as db, db:
        assert db.execute("SELECT state FROM migration").fetchone() == ("scanning",)
        db.execute("UPDATE tracks SET position = 0 WHERE url = 'url0'")
    assert len(LibraryManager(str(tmp_path)).count_atoms()) == 2


def test_transactional_upgrade_and_future_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    library = LibraryManager(str(tmp_path))
    assert not library.count_atoms()
    database = tmp_path / "library.sqlite3"

    def broken(db: sqlite3.Connection) -> None:
        db.execute("CREATE TABLE unfinished (name TEXT)")
        raise sqlite3.DatabaseError("failed step")

    monkeypatch.setattr(schema, "STEPS", (*schema.STEPS, broken))
    with pytest.raises(LibraryError, match="failed step"):
        library.count_atoms()
    with closing(sqlite3.connect(database)) as db, db:
        assert db.execute("PRAGMA user_version").fetchone() == (1,)
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='unfinished'").fetchone()
        db.execute("PRAGMA user_version = 999")
    original = database.read_bytes()
    with pytest.raises(LibraryError, match="Unsupported schema version"):
        library.count_atoms()
    assert database.read_bytes() == original


@pytest.mark.parametrize("damage", [b"", b"bad database", None])
def test_unavailable_database_is_reported_and_preserved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: bytes | None,
) -> None:
    root = tmp_path / "stream_downloads/audio_library"
    root.mkdir(parents=True)
    monkeypatch.setattr(config, "OUTPUT_DIR", str(tmp_path))
    monkeypatch.setattr(config, "AUDIO_LIBRARY", str(root))
    database = tmp_path / "library.sqlite3"
    assert not LibraryManager(str(root)).count_atoms()
    backup = tmp_path / "backup"
    backup.write_bytes(database.read_bytes())
    seed(root, 1)
    if damage is None:
        def deny(*args: object, **kwargs: object) -> None:
            raise PermissionError("access denied")

        monkeypatch.setattr(sqlite3, "connect", deny)
    else:
        database.write_bytes(damage)
    original = database.read_bytes()
    app = Application(frontend_dir=tmp_path)
    try:
        app.start_library_loading()
        app.library_thread.join(5)
        scan = app.app.test_client().get("/library").json["scan"]
        assert scan["state"] == "failed"
        assert str(database) in scan["error"] and "permissions" in scan["error"]
        assert database.read_bytes() == original
    finally:
        app.job_manager.shutdown()
    monkeypatch.undo()
    database.write_bytes(backup.read_bytes())
    assert not app.audio_library.count_atoms()
