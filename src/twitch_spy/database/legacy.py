"""One-time CSV snapshot and resumable local metadata enrichment."""

from collections.abc import Iterable, Iterator
import csv
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
from threading import Event
import unicodedata

from twitch_spy.media_downloader.audio_metadata import AudioMetadata, read_mp3_metadata
from twitch_spy.media_downloader.youtube import thumbnail_cache_name

from .connection import transaction
from .records import Track, checkpoint, save


BATCH_SIZE = 48
FILES = (
    ("failed_downloads.txt", "failed"),
    ("local_storage.txt", "finished"),
    ("failed_split.txt", "split"),
)


def normalize_string(value: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "-", unicodedata.normalize("NFKC", value)).strip("-").lower()


def index_files(directory: Path) -> dict[str, str]:
    index: dict[str, str] = {}
    with os.scandir(directory) as entries:
        for entry in entries:
            if entry.is_file():
                index.setdefault(normalize_string(os.path.splitext(entry.name)[0]), entry.path)
    return index


def entries(path: Path) -> dict[str, tuple[str | None, str | None, str | None]]:
    result = {}
    try:
        stream = path.open(encoding="utf-8", errors="replace", newline="")
    except FileNotFoundError:
        return result
    with stream:
        for row in csv.reader(stream):
            if not row:
                continue
            if len(row) > 4:
                row = [row[0], ",".join(row[1:-2]), *row[-2:]]
            row += ["None"] * (4 - len(row))
            # The old loader kept the first position and the last values per URL.
            title, media, artwork = (None if x == "None" else x.strip() for x in row[1:])
            result[row[0].strip()] = title, media, artwork
    return result


def error_detail(storage: Path, url: str) -> str | None:
    key = hashlib.sha256(url.encode()).hexdigest()
    try:
        return (storage / "errors" / f"{key}.txt").read_text(encoding="utf-8")
    except FileNotFoundError:
        return None


def raise_walk_error(error: OSError) -> None:
    raise error


def snapshot(root: Path) -> Iterator[Track]:
    folder = 0
    for directory, children, _ in os.walk(root, onerror=raise_walk_error):
        if "storage" not in children:
            continue
        children[:] = [name for name in children if name not in {"storage", "thumbnails"}]
        storage = Path(directory) / "storage"
        media_index = index_files(Path(directory))
        thumbs = Path(directory) / "thumbnails"
        artwork_index = index_files(thumbs) if thumbs.is_dir() else {}
        for filename, kind in FILES:
            for position, (url, fields) in enumerate(entries(storage / filename).items()):
                title, media, artwork = fields
                if kind != "split":
                    if not media or not os.path.isfile(media):
                        media = media_index.get(normalize_string(title)) if title else None
                    if not artwork or not os.path.isfile(artwork):
                        artwork = (
                            artwork_index.get(normalize_string(thumbnail_cache_name(title, url)))
                            or artwork_index.get(normalize_string(title))
                        ) if title else None
                error = error_detail(storage, url) if kind != "finished" else None
                yield Track(directory, kind, url, folder, position, title, media, artwork, error)
        folder += 1


def decode_track(value: str) -> Track:
    try:
        return Track(*json.loads(value))
    except (TypeError, ValueError) as exc:
        raise sqlite3.DatabaseError("Invalid import checkpoint") from exc


def checkpoints(db: sqlite3.Connection) -> list[Track]:
    return [decode_track(row[0]) for row in db.execute("SELECT expected FROM import_progress")]


def reconcile(db: sqlite3.Connection, source: Iterable[Track]) -> None:
    tracks = (Track(**row) for row in db.execute("SELECT * FROM tracks"))
    actual = {track.key: track for track in tracks}
    for expected in source:
        if actual.pop(expected.key, None) != expected:
            raise sqlite3.DatabaseError(f"Import mismatch for {expected.key}")
    if actual:
        raise sqlite3.DatabaseError(f"Unexpected imported record {next(iter(actual))}")


def state(db: sqlite3.Connection) -> str:
    row = db.execute("SELECT state FROM migration").fetchone()
    if not row or row[0] not in {"pending", "scanning", "complete"}:
        raise sqlite3.DatabaseError("Invalid library import state")
    return row[0]


def prepare(db: sqlite3.Connection, root: Path) -> None:
    if state(db) != "pending":
        return
    with transaction(db):
        if state(db) != "pending":
            return
        source = list(snapshot(root))
        for track in source:
            save(db, track, scanned=track.kind == "split")
        reconcile(db, source)
        db.execute("UPDATE migration SET state = 'scanning'")


def finish(db: sqlite3.Connection, stop: Event | None) -> bool:
    if state(db) == "complete":
        return True
    while not (stop and stop.is_set()):
        batch = db.execute(
            "SELECT expected FROM import_progress WHERE scanned = 0 LIMIT ?", (BATCH_SIZE,)
        ).fetchall()
        if not batch:
            with transaction(db):
                if state(db) != "complete":
                    reconcile(db, checkpoints(db))
                    db.execute("DELETE FROM import_progress")
                    db.execute("UPDATE migration SET state = 'complete'")
            return True

        # Do file I/O outside the write transaction so downloads can finish.
        updates: list[Track] = []
        for row in batch:
            if stop and stop.is_set():
                return False
            track = decode_track(row[0])
            metadata = read_mp3_metadata(track.media) if track.media else AudioMetadata()
            updates.append(replace(
                track, artist=metadata.artist, duration=metadata.duration_seconds,
                added=metadata.added_at if track.kind == "finished" else None,
            ))
        with transaction(db):
            for track in updates:
                pending = db.execute("""
                    SELECT 1 FROM import_progress
                    WHERE directory = ? AND kind = ? AND url = ? AND scanned = 0
                """, track.key).fetchone()
                if pending:
                    db.execute("""
                        UPDATE tracks SET artist = ?, duration = ?, added = ?
                        WHERE directory = ? AND kind = ? AND url = ?
                    """, (track.artist, track.duration, track.added, *track.key))
                    checkpoint(db, track, scanned=True)
    return False
