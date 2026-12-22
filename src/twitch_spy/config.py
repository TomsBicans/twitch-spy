import os.path as path
import os

OUTPUT_DIR: str
STREAM_DOWNLOADS: str = None
LOG_DIR: str = None
AUDIO_LIBRARY: str = None
ANDROID_DEST: str = None
ADB_EXE: str = None
FFMPEG_LOCATION: str = None


def create_directory_if_not_exists(directory_path: str):
    if not os.path.exists(directory_path):
        os.makedirs(directory_path)
    return directory_path


def init(output_dir: str, android_dest: str = "/sdcard/SdCardBackup/Music", adb_exe: str | None = None, ffmpeg_location: str | None = None):
    global OUTPUT_DIR, STREAM_DOWNLOADS, LOG_DIR, AUDIO_LIBRARY, ANDROID_DEST, ADB_EXE, FFMPEG_LOCATION
    output_dir = path.abspath(output_dir)
    OUTPUT_DIR = output_dir
    STREAM_DOWNLOADS = path.join(output_dir, "stream_downloads")
    LOG_DIR = path.join(output_dir, "logs")
    AUDIO_LIBRARY = path.join(STREAM_DOWNLOADS, "audio_library")
    ANDROID_DEST = android_dest
    ADB_EXE = adb_exe
    FFMPEG_LOCATION = ffmpeg_location
    create_directory_if_not_exists(STREAM_DOWNLOADS)
    create_directory_if_not_exists(LOG_DIR)
    create_directory_if_not_exists(AUDIO_LIBRARY)
