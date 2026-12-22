from collections.abc import Callable
import sqlite3


def create_library(db: sqlite3.Connection) -> None:
    db.execute("""
        CREATE TABLE tracks (
            directory TEXT NOT NULL, kind TEXT NOT NULL, url TEXT NOT NULL,
            folder_position INTEGER NOT NULL, position INTEGER NOT NULL,
            title TEXT, media TEXT, artwork TEXT, error TEXT,
            artist TEXT, duration REAL, added REAL,
            PRIMARY KEY (directory, kind, url)
        )
    """)
    db.execute("CREATE TABLE migration (state TEXT NOT NULL)")
    db.execute("INSERT INTO migration VALUES ('pending')")
    db.execute("""
        CREATE TABLE import_progress (
            directory TEXT, kind TEXT, url TEXT, expected TEXT NOT NULL,
            scanned INTEGER NOT NULL, PRIMARY KEY (directory, kind, url)
        )
    """)
    db.execute("CREATE INDEX pending_metadata ON import_progress(scanned)")


STEPS: tuple[Callable[[sqlite3.Connection], None], ...] = (create_library,)


def upgrade(db: sqlite3.Connection) -> None:
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if not 0 <= version <= len(STEPS):
        raise sqlite3.DatabaseError(f"Unsupported schema version {version}. Update Twitch Spy.")
    for number, step in enumerate(STEPS[version:], version + 1):
        with db:
            db.execute("BEGIN IMMEDIATE")
            step(db)
            db.execute(f"PRAGMA user_version = {number}")
