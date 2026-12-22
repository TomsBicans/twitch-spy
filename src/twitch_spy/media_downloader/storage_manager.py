import base64
from collections.abc import Iterator
import os
from pathlib import Path
from threading import Event

from twitch_spy import config
from twitch_spy.database.legacy import normalize_string
from twitch_spy.database.records import Track
from twitch_spy.database.repository import LibraryRepository
from twitch_spy.media_downloader import youtube
from twitch_spy.media_downloader.atomizer import Atom
from twitch_spy.media_downloader.constants import CONTENT_MODE, PROCESS_STATUS


def repository(directory: Path) -> LibraryRepository:
    if config.AUDIO_LIBRARY and directory.is_relative_to(config.AUDIO_LIBRARY):
        return LibraryRepository(Path(config.AUDIO_LIBRARY), Path(config.OUTPUT_DIR))
    return LibraryRepository(directory, directory)


def restored_atom(track: Track) -> Atom:
    atom = Atom(
        track.url, CONTENT_MODE.AUDIO, track.directory,
        content_title=track.title or track.url.split("/")[-1],
        media_file_os_path=track.media, artist=track.artist,
        duration_seconds=track.duration, added_at=track.added,
    )
    atom.update_status(PROCESS_STATUS(track.kind))
    atom.thumbnail_file_os_path = track.artwork
    atom.error_message = track.error
    return atom


class StorageManager:
    def __init__(self, download_dir: str) -> None:
        directory = Path(download_dir).absolute()
        (directory / "thumbnails").mkdir(parents=True, exist_ok=True)
        self.download_dir = str(directory)
        self.repository = repository(directory)

    def already_downloaded(self, url: str) -> bool:
        return self.repository.lookup(self.download_dir, "finished", url) is not None

    def mark_successful_download(self, atom: Atom) -> None:
        self.repository.record(
            self.download_dir, "finished", atom.url, atom.content_title,
            media=atom.media_file_os_path, artwork=atom.thumbnail_file_os_path,
            artist=atom.artist, duration=atom.duration_seconds, added=atom.added_at,
        )

    def remove_failed_entry(self, url: str) -> None:
        self.repository.clear_failure(self.download_dir, url)

    def read_download_error(self, url: str) -> str | None:
        track = self.repository.lookup(self.download_dir, "failed", url)
        return track.error if track else None

    def troublesome_download(
        self, url: str, title: str | None = None, error_message: str | None = None
    ) -> None:
        self.repository.record(self.download_dir, "failed", url, title, error=error_message)

    def troublesome_split(self, url: str, title: str | None = None) -> None:
        self.repository.record(self.download_dir, "split", url, title)

    def generate_atoms(self, refresh_titles: bool = False) -> list[Atom]:
        atoms = []
        for track in self.repository.tracks(self.download_dir):
            atom = restored_atom(track)
            if refresh_titles and not track.title:
                title = youtube.get_video_title(track.url)
                if title:
                    self.repository.set_title(track, title)
                    atom.content_title = title
            if track.artwork and os.path.isfile(track.artwork):
                atom.thumbnail_image_in_base64 = base64.b64encode(Path(track.artwork).read_bytes()).decode()
            atoms.append(atom)
        return atoms


class LibraryManager:
    def __init__(self, library_dir: str) -> None:
        self.repository = repository(Path(library_dir).absolute())

    def count_atoms(self) -> list[Atom]:
        return list(self.iter_atoms())

    def iter_atoms(self, stop_event: Event | None = None) -> Iterator[Atom]:
        for track in self.repository.tracks(stop=stop_event):
            if stop_event and stop_event.is_set():
                break
            yield restored_atom(track)


def find_mp3file_with_title(title: str) -> str | None:
    normalized_title = normalize_string(title)
    for root, _, files in os.walk(config.AUDIO_LIBRARY):
        for file in files:
            if file.endswith(".mp3") and normalize_string(os.path.splitext(file)[0]) == normalized_title:
                return os.path.join(root, file)
    return None
