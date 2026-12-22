import hashlib
from pathlib import Path
import sys
from unittest.mock import Mock

import pytest

from twitch_spy import config
from twitch_spy.database.legacy import normalize_string
from twitch_spy.media_downloader import storage_manager, youtube
from twitch_spy.media_downloader.atomizer import Atom
from twitch_spy.media_downloader.constants import CONTENT_MODE
from twitch_spy.media_downloader.storage_manager import LibraryManager, StorageManager


def test_fresh_library_and_independent_workers(tmp_path: Path) -> None:
    first = StorageManager(str(tmp_path))
    second = StorageManager(str(tmp_path))
    url = "https://example.com/file1"
    assert not first.already_downloaded(url)
    assert (tmp_path / "library.sqlite3").is_file()
    assert not (tmp_path / "storage").exists()
    title = "JACKBOYS, Travis Scott - OUT WEST (Audio) ft. Young Thug"
    first.mark_successful_download(Atom(url, CONTENT_MODE.AUDIO, str(tmp_path), title))
    assert second.already_downloaded(url)
    assert second.generate_atoms()[0].content_title == title
    assert not StorageManager(str(tmp_path / "other")).already_downloaded(url)


def test_import_preserves_duplicates_errors_and_artwork(tmp_path: Path) -> None:
    storage = tmp_path / "storage"
    (storage / "errors").mkdir(parents=True)
    (tmp_path / "thumbnails").mkdir()
    url = "https://example.com/video"
    title = "JACKBOYS, Travis Scott - OUT WEST"
    (storage / "local_storage.txt").write_text(
        f"{url},Old title\nother,Video Title\n{url},{title},None,None\n"
    )
    (storage / "failed_downloads.txt").write_text("failed,Oops\n")
    (storage / "failed_split.txt").write_text("split,Split title\n")
    key = hashlib.sha256(b"failed").hexdigest()
    (storage / "errors" / f"{key}.txt").write_text("Failure\nDetails")
    keyed = tmp_path / "thumbnails" / f"{youtube.thumbnail_cache_name(title, url)}.jpg"
    fallback = tmp_path / "thumbnails/Video_Title.jpg"
    for path in (keyed, fallback):
        path.write_bytes(b"art")
    original = {p: p.read_bytes() for p in storage.rglob("*.txt")}
    assert len(LibraryManager(str(tmp_path)).count_atoms()) == 3
    for path, content in original.items():
        assert path.read_bytes() == content
        path.unlink()
    manager = StorageManager(str(tmp_path))
    failed, first, second = manager.generate_atoms()
    assert failed.error_message == "Failure\nDetails"
    assert first.content_title == title
    assert first.thumbnail_file_os_path == str(keyed)
    assert second.thumbnail_file_os_path == str(fallback)
    assert manager.already_downloaded(url)
    manager.troublesome_split("split")
    split = manager.repository.lookup(str(tmp_path), "split", "split")
    assert split and split.title == "Split title"


def test_find_mp3file_matches_full_width_punctuation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    assert normalize_string("WHAT TO DO?") == normalize_string("WHAT TO DO？")
    audio_path = tmp_path / "JACKBOYS, Travis Scott - WHAT TO DO？ (Audio).mp3"
    audio_path.write_bytes(b"audio")
    monkeypatch.setattr(config, "AUDIO_LIBRARY", str(tmp_path))
    assert storage_manager.find_mp3file_with_title(
        "JACKBOYS, Travis Scott - WHAT TO DO? (Audio)"
    ) == str(audio_path)


def test_title_refresh_is_explicit(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    instance = StorageManager(str(tmp_path))
    url = "https://www.youtube.com/watch?v=video"
    instance.troublesome_download(url)
    fetch = Mock(return_value="Video title")
    monkeypatch.setattr(youtube, "get_video_title", fetch)
    monkeypatch.setattr(sys, "stderr", None)
    assert instance.generate_atoms()[0].url == url
    fetch.assert_not_called()
    assert instance.generate_atoms(refresh_titles=True)[0].content_title == "Video title"
    assert instance.generate_atoms()[0].content_title == "Video title"
    fetch.assert_called_once_with(url)
