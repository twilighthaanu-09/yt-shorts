#!/usr/bin/env python3
import os
import argparse
import sys
import shutil
import traceback
from pathlib import Path
from dotenv import load_dotenv

from youtube_utils import download_youtube_video
from transcribe import transcribe_audio
from short_planner import plan_short_from_transcript
from video_editor import create_short_video

load_dotenv()

TEMP_DIR = Path(os.getenv("TEMP_DIR", "tmp"))
OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR", "outputs"))
SHORTS_DIR_NAME = "shorts"

TEMP_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
SHORTS_DIR = OUTPUT_DIR / SHORTS_DIR_NAME
SHORTS_DIR.mkdir(parents=True, exist_ok=True)


def read_url_from_stdin(timeout_chars=8192):
    if sys.stdin is None or sys.stdin.isatty():
        return None
    try:
        data = sys.stdin.read(timeout_chars)
    except TypeError:
        data = sys.stdin.read()
    if not data:
        return None
    return data.strip()


def ask_for_url_interactively():
    try:
        return input("Enter the YouTube URL: ").strip()
    except KeyboardInterrupt:
        print("\nInterrupted. Exiting.")
        sys.exit(1)


def resolve_youtube_url(cli_url: str = None) -> str:
    if cli_url:
        return cli_url.strip()
    piped = read_url_from_stdin()
    if piped:
        lines = [l.strip() for l in piped.splitlines() if l.strip()]
        if lines:
            return lines[0]
    url = ask_for_url_interactively()
    if not url:
        raise RuntimeError("No YouTube URL provided.")
    return url


def _sanitize_filename(name: str) -> str:
    keep = "".join(c for c in name if c.isalnum() or c in " ._-")
    keep = keep.strip().replace(" ", "_")
    return keep[:180] or "short_video"


def _ensure_ffmpeg_available():
    ffmpeg_path = shutil.which("ffmpeg")
    if ffmpeg_path:
        return True
    common = Path("C:/ffmpeg/bin/ffmpeg.exe")
    if common.exists():
        return True
    return False


def _list_shorts(limit: int = 10):
    """
    Return sorted list of mp4 paths in SHORTS_DIR (newest first).
    """
    files = sorted(SHORTS_DIR.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[:limit], len(files)


def run_pipeline(youtube_url: str, target_duration: int = 45, whisper_model: str = None):
    print("Starting pipeline for:", youtube_url)
    print("Downloading video...")
    video_path = download_youtube_video(youtube_url, out_dir=TEMP_DIR)
    print(f"Downloaded to: {Path(video_path).resolve()}")

    print("Extracting & transcribing audio (whisper)...")
    whisper_model = whisper_model or os.getenv("WHISPER_MODEL", "base")
    transcript, segments = transcribe_audio(video_path, model_name=whisper_model, out_dir=TEMP_DIR)
    print("Transcription finished. Transcript length (chars):", len(transcript))

    print("Asking planner to generate a short plan (engaging + faithful)...")
    plan = plan_short_from_transcript(transcript, segments, target_duration=target_duration)
    seg_count = len(plan.get("segments", []))
    print("Plan received. Segments selected:", seg_count)

    print("Checking runtime dependencies...")
    if not _ensure_ffmpeg_available():
        print("WARNING: ffmpeg not found on PATH. MoviePy requires ffmpeg to write video files.")
        print("Install ffmpeg and add to PATH: https://ffmpeg.org/download.html")

    print("Creating short video...")

    safe_name = _sanitize_filename(Path(video_path).stem)
    out_filename = f"short_{safe_name}.mp4"
    out_path = SHORTS_DIR / out_filename

    created_paths = []
    try:
        create_short_video(str(video_path), plan, str(out_path), target_resolution=(1080, 1920))
        created_paths.append(out_path.resolve())
        print("")
        print("✅ Short created successfully.")
    except Exception as e:
        print("")
        print("❌ Failed to create short video. Exception traceback:")
        traceback.print_exc()
        # Attempt fallback write to TEMP_DIR
        fallback = TEMP_DIR / out_filename
        try:
            print("")
            print("Attempting fallback write to temporary directory:", fallback.resolve())
            create_short_video(str(video_path), plan, str(fallback), target_resolution=(1080, 1920))
            created_paths.append(fallback.resolve())
            print("Fallback succeeded. Short written to:", fallback.resolve())
        except Exception:
            print("")
            print("Fallback also failed. No short was written by create_short_video.")
            print("Common causes:")
            print(" - ffmpeg is not installed or not on PATH")
            print(" - MoviePy/TextClip/ImageMagick issues (if video_editor uses TextClip)")
            print(" - Pillow / font issues when rendering text")
            print("")
            print("What to do next:")
            print(" 1) Ensure ffmpeg is installed and 'ffmpeg -version' works in a terminal.")
            print(" 2) Use the PIL-based video_editor (no TextClip) or I can patch it for you.")
            print(" 3) Re-run and paste the full traceback here for further help.")

    # After attempts, always list what shorts exist in outputs/shorts
    recent_files, total_count = _list_shorts(limit=20)
    print("\n--- Short output summary ---")
    print("Shorts directory:", SHORTS_DIR.resolve())
    print("Total .mp4 files in shorts directory:", total_count)
    if total_count > 0:
        print("Most recent files:")
        for p in recent_files:
            try:
                size_mb = round(p.stat().st_size / (1024 * 1024), 2)
                print(f" - {p.resolve()}  ({size_mb} MB)  modified: {p.stat().st_mtime}")
            except Exception:
                print(f" - {p}")
    else:
        print("No .mp4 files found in the shorts directory.")

    if created_paths:
        print("\nCreated/written files during this run:")
        for p in created_paths:
            print(" -", p)
        # convenience helper
        print("\nPowerShell: to open the folder containing the short, run:")
        print(f"    explorer \"{SHORTS_DIR.resolve()}\"")
    print("----------------------------\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Create YouTube short from long video")
    parser.add_argument("--youtube-url", type=str, default=None, help="YouTube URL for the long video")
    parser.add_argument("--duration", type=int, default=45, help="target short duration in seconds")
    parser.add_argument("--whisper-model", type=str, default=None, help="whisper model (tiny/base/small/medium/large)")
    args = parser.parse_args()

    url = resolve_youtube_url(args.youtube_url)
    if not url:
        print("No URL supplied. Exiting.")
        sys.exit(1)

    run_pipeline(url, target_duration=args.duration, whisper_model=args.whisper_model)
