import os.path as path
import os
import csv
import hashlib
from pathlib import Path
import tempfile
import threading
import re
import base64
import sys
import unicodedata
from collections.abc import Iterator
from twitch_spy.config import AUDIO_LIBRARY
from twitch_spy.media_downloader.atomizer import Atom
from twitch_spy.media_downloader.audio_metadata import AudioMetadata, read_mp3_metadata
import twitch_spy.media_downloader.constants as const
import twitch_spy.media_downloader.youtube as youtube
from enum import Enum
from typing import List, Tuple, Optional
from twitch_spy.system_logger import logger
from tqdm import tqdm
from concurrent.futures import ThreadPoolExecutor


# Workers create separate managers for the same library files.
_storage_write_lock = threading.RLock()


def progress(iterable=None, **kwargs):
    kwargs.setdefault("disable", not callable(getattr(sys.stderr, "write", None)))
    return tqdm(iterable, **kwargs)


class StorageFiles(Enum):
    STORAGE_FOLDER = "storage"
    THUMBNAILS_FOLDER = "thumbnails"
    LOCAL_STORAGE = "local_storage.txt"
    FAILED_DOWNLOADS = "failed_downloads.txt"
    FAILED_SPLIT = "failed_split.txt"


class StorageManager:
    def __init__(self, download_dir: str) -> None:
        self.lock = threading.Lock()
        self.download_dir = download_dir
        self.storage_folder = self.ensure_folder_exists(
            path.join(self.download_dir, StorageFiles.STORAGE_FOLDER.value)
        )
        self.thumbnails_folder = self.ensure_folder_exists(
            path.join(self.download_dir, StorageFiles.THUMBNAILS_FOLDER.value)
        )
        self.storage_file = self.ensure_file_exists(
            path.join(self.storage_folder, StorageFiles.LOCAL_STORAGE.value)
        )
        self.failed_downloads = self.ensure_file_exists(
            path.join(self.storage_folder, StorageFiles.FAILED_DOWNLOADS.value)
        )
        self.failed_split = self.ensure_file_exists(
            path.join(self.storage_folder, StorageFiles.FAILED_SPLIT.value)
        )

    @staticmethod
    def ensure_folder_exists(folder_path: str) -> str:
        os.makedirs(folder_path, exist_ok=True)
        return folder_path

    @staticmethod
    def ensure_file_exists(file_path: str) -> str:
        if not path.exists(file_path):
            StorageManager.create_file(file_path)
        return file_path

    @staticmethod
    def read_file(location: str):
        with open(location, "r", encoding="utf-8", errors="replace") as f:
            return f.read()

    @staticmethod
    def create_file(location: str):
        with open(location, "w", encoding="utf-8") as f:
            pass
        return location

    def add_entry(
        self,
        location: str,
        url: str,
        title: str = None,
        media_path: str = None,
        thumbnail_path: str = None,
    ):
        with _storage_write_lock, self.lock:
            with open(
                location, "a", encoding="utf-8", errors="replace", newline=""
            ) as f:
                csv.writer(f, lineterminator="\n").writerow(
                    [
                        url,
                        title if title else "None",
                        media_path if media_path else "None",
                        thumbnail_path if thumbnail_path else "None",
                    ]
                )
            return location

    def already_downloaded(self, url: str) -> bool:
        with self.lock:
            if not path.exists(self.storage_file):
                return False
            return any(entry_url == url for entry_url, *_ in self.read_entries(self.storage_file))

    def mark_successful_download(self, url: str, title: str = None):
        self.add_entry(self.storage_file, url, title)

    def remove_failed_entry(self, url: str):
        with _storage_write_lock, self.lock:
            entries = [
                entry
                for entry in self.read_entries(self.failed_downloads)
                if entry[0] != url
            ]
            self._write_entries(self.failed_downloads, entries)
            self._error_path(url).unlink(missing_ok=True)

    def _error_path(self, url: str) -> Path:
        key = hashlib.sha256(url.encode("utf-8")).hexdigest()
        return Path(self.storage_folder) / "errors" / f"{key}.txt"

    def read_download_error(self, url: str) -> str | None:
        try:
            return self._error_path(url).read_text(encoding="utf-8")
        except FileNotFoundError:
            return None

    def troublesome_download(
        self, url: str, title: str | None = None, error_message: str | None = None
    ) -> None:
        if error_message is not None:
            error_path = self._error_path(url)
            error_path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=error_path.parent, delete=False
            ) as error_file:
                temporary_path = Path(error_file.name)
                error_file.write(error_message)
            try:
                temporary_path.replace(error_path)
            finally:
                temporary_path.unlink(missing_ok=True)
        if not any(
            entry_url == url for entry_url, *_ in self.read_entries(self.failed_downloads)
        ):
            self.add_entry(self.failed_downloads, url, title)

    def troublesome_split(self, url: str, title: str = None):
        if not any(
            entry_url == url for entry_url, *_ in self.read_entries(self.failed_split)
        ):
            self.add_entry(self.failed_split, url, title)

    def read_entries(
        self, location: str
    ) -> List[Tuple[str, Optional[str], Optional[str], Optional[str]]]:
        entries = []
        if not path.exists(location):
            return entries
        with open(location, "r", encoding="utf-8", errors="replace", newline="") as f:
            rows = csv.reader(f)
            for row in rows:
                if not row:
                    continue
                if len(row) > 4:
                    row = [row[0], ",".join(row[1:-2]), row[-2], row[-1]]
                row += ["None"] * (4 - len(row))

                url = row[0].strip()
                title = row[1].strip() if row[1] != "None" else None
                media_path = row[2].strip() if row[2] != "None" else None
                thumbnail_path = row[3].strip() if row[3] != "None" else None
                entries.append((url, title, media_path, thumbnail_path))
        return entries

    @staticmethod
    def _write_entries(location: str, entries) -> None:
        with open(location, "w", encoding="utf-8", errors="replace", newline="") as f:
            writer = csv.writer(f, lineterminator="\n")
            for url, title, media_path, thumbnail_path in entries:
                writer.writerow(
                    [
                        url,
                        title if title else "None",
                        media_path if media_path else "None",
                        thumbnail_path if thumbnail_path else "None",
                    ]
                )

    def update_entry_title(self, location: str, url: str, new_title: str):
        with _storage_write_lock, self.lock:
            # Read existing entries
            entries = self.read_entries(location)

            # Update the title for the matching URL
            updated_entries = []
            for entry_url, entry_title, media_path, thumbnail_path in entries:
                if entry_url == url:
                    updated_entries.append(
                        (entry_url, new_title, media_path, thumbnail_path)
                    )
                else:
                    updated_entries.append(
                        (entry_url, entry_title, media_path, thumbnail_path)
                    )

            # Write updated entries back to the file
            self._write_entries(location, updated_entries)

    def generate_atoms(self, refresh_titles: bool = False) -> List[Atom]:
        return list(self.iter_atoms(refresh_titles=refresh_titles))

    def iter_atoms(
        self, refresh_titles: bool = False, *, lazy_thumbnails: bool = False,
        stop_event: threading.Event | None = None,
    ) -> Iterator[Atom]:
        media_index = self._index_files(self.download_dir)
        thumbnail_index = self._index_files(self.thumbnails_folder)
        file_statuses = {
            StorageFiles.FAILED_DOWNLOADS.value: const.PROCESS_STATUS.FAILED,
            StorageFiles.LOCAL_STORAGE.value: const.PROCESS_STATUS.FINISHED,
        }

        progress_lock = threading.Lock()

        def fetch_title(url, pbar: tqdm, progress_lock: threading.Lock):
            title = youtube.get_video_title(url)
            with progress_lock:
                pbar.update(1)
            return title

        for file_name, status in progress(
            file_statuses.items(), desc="Processing files"
        ):
            file_path = path.join(self.storage_folder, file_name)
            if path.exists(file_path):
                with _storage_write_lock:
                    entries = self.read_entries(file_path)
                updated_entries = {
                    url: (title, media_path, thumbnail_path)
                    for url, title, media_path, thumbnail_path in entries
                }

                if refresh_titles:
                    urls_to_refresh = [
                        url
                        for url, title, _media_path, _thumbnail_path in entries
                        if not title
                    ]

                    with ThreadPoolExecutor(max_workers=15) as executor:
                        with progress(
                            total=len(urls_to_refresh),
                            position=0,
                        ) as pbar:
                            new_titles = list(
                                executor.map(
                                    lambda url: fetch_title(url, pbar, progress_lock),
                                    urls_to_refresh,
                                )
                            )

                    for url, new_title in zip(urls_to_refresh, new_titles):
                        title, media_path, thumbnail_path = updated_entries[url]
                        updated_entries[url] = (new_title, media_path, thumbnail_path)

                    for url, (title, media_path, thumbnail_path) in progress(
                        updated_entries.items(),
                        desc=f"Processing entries for {file_path}",
                    ):
                        self.update_entry_title(
                            path.join(
                                self.download_dir,
                                StorageFiles.STORAGE_FOLDER.value,
                                file_name,
                            ),
                            url,
                            title,
                        )
                for url, (title, media_path, thumbnail_path) in updated_entries.items():
                    if stop_event is not None and stop_event.is_set():
                        return
                    if not media_path or not path.isfile(media_path):
                        media_path = media_index.get(normalize_string(title)) if title else None
                    if not thumbnail_path or not path.isfile(thumbnail_path):
                        thumbnail_path = (
                            thumbnail_index.get(normalize_string(youtube.thumbnail_cache_name(title, url)))
                            or thumbnail_index.get(normalize_string(title))
                        ) if title else None
                    thumbnail_base64 = (
                        self.read_img_base64(thumbnail_path)
                        if thumbnail_path and not lazy_thumbnails else None
                    )
                    metadata = read_mp3_metadata(media_path) if media_path else AudioMetadata()
                    a = Atom(
                        url,
                        content_type=const.CONTENT_MODE.AUDIO,
                        download_dir=self.download_dir,
                        content_title=title if title else url.split("/")[-1],
                        media_file_os_path=media_path,
                        thumbnail_image_in_base64=thumbnail_base64,
                        artist=metadata.artist,
                        duration_seconds=metadata.duration_seconds,
                        added_at=metadata.added_at if status == const.PROCESS_STATUS.FINISHED else None,
                    )
                    a.update_status(status)
                    a.thumbnail_file_os_path = thumbnail_path
                    if status == const.PROCESS_STATUS.FAILED:
                        a.error_message = self.read_download_error(url)
                    yield a

    @staticmethod
    def _index_files(directory: str) -> dict[str, str]:
        index: dict[str, str] = {}
        with os.scandir(directory) as entries:
            for entry in entries:
                if entry.is_file():
                    index.setdefault(normalize_string(path.splitext(entry.name)[0]), entry.path)
        return index

    def _find_file_path(self, dir: str, title: str | None) -> Optional[str]:
        if not title:
            return None
        normalized_title = normalize_string(title).lower()
        for file in os.listdir(dir):
            normalized_file_name = normalize_string(path.splitext(file)[0])
            if normalized_file_name == normalized_title:
                return path.join(dir, file)
        return None

    def _find_thumbnail_path(
        self, title: str | None, url: str, stored_path: str | None
    ) -> Optional[str]:
        if stored_path and path.isfile(stored_path):
            return stored_path
        if not title:
            return None

        thumbnail_path = self._find_file_path(
            self.thumbnails_folder, youtube.thumbnail_cache_name(title, url)
        )
        if thumbnail_path:
            return thumbnail_path

        # Existing libraries used title-only thumbnail names before URL-based keys.
        return self._find_file_path(self.thumbnails_folder, title)

    def read_img_base64(self, filepath: str) -> str:
        if os.path.exists(filepath):
            with open(filepath, "rb") as image_file:
                return base64.b64encode(image_file.read()).decode("utf-8")
        else:
            return ""


class LibraryManager:
    def __init__(self, library_dir: str) -> None:
        self.library_dir = library_dir

    def count_atoms(self) -> List[Atom]:
        return list(self.iter_atoms())

    def iter_atoms(self, stop_event: threading.Event | None = None) -> Iterator[Atom]:
        def walk_error(error: OSError) -> None:
            raise error

        for dirpath, dirnames, _filenames in os.walk(self.library_dir, onerror=walk_error):
            if stop_event is not None and stop_event.is_set():
                return
            if "storage" in dirnames:
                storage_manager = StorageManager(dirpath)
                yield from storage_manager.iter_atoms(lazy_thumbnails=True, stop_event=stop_event)
                dirnames[:] = [name for name in dirnames if name not in {"storage", "thumbnails"}]


def normalize_string(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    # Replace spaces with hyphens
    s = s.replace(" ", "-")
    # Replace all other non-alphanumeric characters with hyphens
    s = re.sub(r"[^a-zA-Z0-9-]", "-", s)
    # Replace multiple consecutive hyphens with a single hyphen
    s = re.sub(r"-+", "-", s)
    # Remove leading and trailing hyphens
    s = s.strip("-")
    return s.lower()


def find_mp3file_with_title(title: str) -> Optional[str]:
    dir = AUDIO_LIBRARY
    normalized_title = normalize_string(title).lower()
    for root, _, files in os.walk(dir):
        for file in files:
            if file.endswith(".mp3"):
                normalized_file_name = normalize_string(path.splitext(file)[0]).lower()
                if normalized_file_name == normalized_title:
                    return path.join(root, file)
    return None
