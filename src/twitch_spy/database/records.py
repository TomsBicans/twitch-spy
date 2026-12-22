from dataclasses import astuple, dataclass
import json
import sqlite3


@dataclass(frozen=True)
class Track:
    directory: str
    kind: str
    url: str
    folder_position: int
    position: int
    title: str | None = None
    media: str | None = None
    artwork: str | None = None
    error: str | None = None
    artist: str | None = None
    duration: float | None = None
    added: float | None = None

    @property
    def key(self) -> tuple[str, str, str]:
        return self.directory, self.kind, self.url


def save(db: sqlite3.Connection, track: Track, *, scanned: bool = True) -> None:
    db.execute("""
        INSERT OR REPLACE INTO tracks
        (directory, kind, url, folder_position, position, title, media, artwork,
         error, artist, duration, added) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, astuple(track))
    checkpoint(db, track, scanned=scanned)


def checkpoint(db: sqlite3.Connection, track: Track, *, scanned: bool) -> None:
    # Keep an independent expected value until final reconciliation, including
    # downloads and retries that supersede a legacy record during the scan.
    db.execute("""
        INSERT OR REPLACE INTO import_progress
        SELECT ?, ?, ?, ?, ? FROM migration WHERE state != 'complete'
    """, (*track.key, json.dumps(astuple(track)), scanned))
