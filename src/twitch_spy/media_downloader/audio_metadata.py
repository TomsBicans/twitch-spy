import logging
from dataclasses import dataclass
from math import isfinite
from os import fstat

from mutagen import MutagenError
from mutagen.easyid3 import EasyID3
from mutagen.id3 import ID3NoHeaderError
from mutagen.mp3 import EasyMP3, HeaderNotFoundError


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AudioMetadata:
    artist: str | None = None
    duration_seconds: float | None = None
    added_at: float | None = None


def read_mp3_metadata(file_path: str) -> AudioMetadata:
    added_at = None
    try:
        with open(file_path, "rb") as media:
            stat = fstat(media.fileno())
            added_at = getattr(stat, "st_birthtime", stat.st_mtime)
            try:
                audio = EasyMP3(media)
                tags = audio.tags
                duration = audio.info.length
            except HeaderNotFoundError:
                # Preserve readable tags when a partial file has no usable audio frames.
                media.seek(0)
                tags = EasyID3(media)
                duration = None
    except ID3NoHeaderError:
        return AudioMetadata(added_at=added_at)
    except (OSError, MutagenError) as error:
        logger.warning("Could not read audio metadata from %s: %s", file_path, error)
        return AudioMetadata(added_at=added_at)

    artists = tags.get("artist", []) if tags is not None else []
    return AudioMetadata(
        artist=", ".join(artist.strip() for artist in artists if artist.strip()) or None,
        duration_seconds=duration if duration is not None and isfinite(duration) and duration > 0 else None,
        added_at=added_at,
    )
