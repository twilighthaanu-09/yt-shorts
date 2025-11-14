import os
from pathlib import Path
import whisper
import json
import subprocess

def extract_audio(video_path: str, out_audio_path: str):
    cmd = [
        "ffmpeg", "-y", "-i", str(video_path),
        "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1",
        str(out_audio_path)
    ]
    subprocess.check_call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out_audio_path

def transcribe_audio(video_path: str, model_name: str = "base", out_dir: str = "./tmp"):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    audio_file = out_dir / (Path(video_path).stem + ".wav")
    extract_audio(video_path, audio_file)

    model = whisper.load_model(model_name)
    result = model.transcribe(str(audio_file), verbose=False)
    segments = []
    for seg in result.get("segments", []):
        segments.append({
            "start": float(seg["start"]),
            "end": float(seg["end"]),
            "text": seg["text"].strip()
        })
    transcript = result.get("text", "")
    with open(out_dir / (Path(video_path).stem + "_transcript.json"), "w", encoding="utf-8") as f:
        json.dump({"text": transcript, "segments": segments}, f, ensure_ascii=False, indent=2)
    return transcript, segments