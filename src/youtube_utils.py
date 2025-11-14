# src/youtube_utils.py  (no ffmpeg required)
from pathlib import Path
import yt_dlp
import os

def download_youtube_video(url: str, out_dir: str = "./tmp") -> str:
    """
    Downloads a single progressive MP4 (includes audio + video)
    so ffmpeg is NOT needed.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Filename template
    template = str(out_dir / "%(title)s-%(id)s.%(ext)s")

    # Request only progressive mp4 (video + audio)
    ydl_opts = {
        "format": "best[ext=mp4][vcodec!^=none][acodec!^=none]/best[ext=mp4]",
        "outtmpl": template,
        "noplaylist": True,
        "quiet": False,
        "no_warnings": True,
        "merge_output_format": None,   # Disable merging
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        filename = ydl.prepare_filename(info)
        # Ensure .mp4 extension
        if not filename.lower().endswith(".mp4"):
            mp4_name = os.path.splitext(filename)[0] + ".mp4"
            if os.path.exists(mp4_name):
                filename = mp4_name
        print(f"✅ Download complete: {filename}")
        return filename
