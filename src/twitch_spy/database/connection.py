from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3
import threading

from .schema import upgrade


class LibraryError(RuntimeError):
    """A storage failure that can be shown in the library view."""


_initialization = threading.Lock()


@contextmanager
def connect(path: Path) -> Iterator[sqlite3.Connection]:
    try:
        with _initialization:
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                if path.stat().st_size == 0:
                    raise sqlite3.DatabaseError("Empty database file")
            except FileNotFoundError:
                existing = False
            else:
                existing = True
            db = sqlite3.connect(path, timeout=30)
            try:
                db.row_factory = sqlite3.Row
                if existing and db.execute("PRAGMA user_version").fetchone()[0] == 0:
                    raise sqlite3.DatabaseError("Unrecognized database")
                upgrade(db)
            except BaseException:
                db.close()
                raise
        with closing(db):
            yield db
    except (sqlite3.Error, OSError, UnicodeError) as exc:
        raise LibraryError(
            f"Cannot load library at {path}. {exc}. Check permissions and disk space "
            "or restore a known good backup, then restart Twitch Spy."
        ) from exc


@contextmanager
def transaction(db: sqlite3.Connection) -> Iterator[None]:
    with db:
        db.execute("BEGIN IMMEDIATE")
        yield
