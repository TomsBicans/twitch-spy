from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
import sqlite3
from threading import Event

from . import legacy
from .connection import connect, transaction
from .records import Track, save


class LibraryRepository:
    def __init__(self, root: Path, output: Path) -> None:
        self.root = root
        self.path = output / "library.sqlite3"

    @contextmanager
    def _open(self) -> Iterator[sqlite3.Connection]:
        with connect(self.path) as db:
            legacy.prepare(db, self.root)
            yield db

    def tracks(self, directory: str | None = None, stop: Event | None = None) -> list[Track]:
        with self._open() as db:
            check = db.execute("PRAGMA quick_check").fetchone()[0]
            if check != "ok":
                raise sqlite3.DatabaseError(check)
            if not legacy.finish(db, stop):
                return []
            rows = db.execute("""
                SELECT * FROM tracks
                WHERE kind != 'split' AND (? IS NULL OR directory = ?)
                ORDER BY folder_position, CASE kind WHEN 'failed' THEN 0 ELSE 1 END, position
            """, (directory, directory))
            return [Track(**row) for row in rows]

    @staticmethod
    def _lookup(db: sqlite3.Connection, directory: str, kind: str, url: str) -> Track | None:
        row = db.execute(
            "SELECT * FROM tracks WHERE directory = ? AND kind = ? AND url = ?",
            (directory, kind, url),
        ).fetchone()
        return Track(**row) if row else None

    def lookup(self, directory: str, kind: str, url: str) -> Track | None:
        with self._open() as db:
            return self._lookup(db, directory, kind, url)

    @staticmethod
    def _clear_failure(db: sqlite3.Connection, directory: str, url: str) -> None:
        db.execute(
            "DELETE FROM tracks WHERE directory = ? AND kind = 'failed' AND url = ?",
            (directory, url),
        )
        db.execute(
            "DELETE FROM import_progress WHERE directory = ? AND kind = 'failed' AND url = ?",
            (directory, url),
        )

    def clear_failure(self, directory: str, url: str) -> None:
        with self._open() as db, transaction(db):
            self._clear_failure(db, directory, url)

    def record(
        self, directory: str, kind: str, url: str, title: str | None,
        *, media: str | None = None, artwork: str | None = None,
        artist: str | None = None, duration: float | None = None,
        added: float | None = None, error: str | None = None,
    ) -> None:
        with self._open() as db, transaction(db):
            previous = self._lookup(db, directory, kind, url)
            if previous:
                if error is not None:
                    save(db, replace(previous, error=error))
                if kind == "finished":
                    self._clear_failure(db, directory, url)
                return
            folder, position = db.execute("""
                SELECT COALESCE(MAX(folder_position) FILTER (WHERE directory = ?),
                                MAX(folder_position) + 1, 0),
                       COALESCE(MAX(position) FILTER (WHERE directory = ? AND kind = ?) + 1, 0)
                FROM tracks
            """, (directory, directory, kind)).fetchone()
            track = Track(directory, kind, url, folder, position, title, media,
                          artwork, error, artist, duration, added)
            save(db, track)
            if kind == "finished":
                self._clear_failure(db, directory, url)

    def set_title(self, track: Track, title: str) -> None:
        with self._open() as db, transaction(db):
            db.execute(
                "UPDATE tracks SET title = ? WHERE directory = ? AND kind = ? AND url = ?",
                (title, *track.key),
            )
