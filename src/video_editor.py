# src/video_editor.py
from moviepy.editor import VideoFileClip, concatenate_videoclips, CompositeVideoClip, ImageClip
from typing import Dict, Tuple
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import numpy as np
import textwrap
import os
import time

def resize_and_center_crop(clip, target_resolution: Tuple[int, int]):
    tw, th = target_resolution
    iw, ih = clip.size
    scale = max(tw / iw, th / ih)
    new_w, new_h = int(iw * scale), int(ih * scale)
    clip_resized = clip.resize((new_w, new_h))
    x1 = (new_w - tw) // 2
    y1 = (new_h - th) // 2
    clip_cropped = clip_resized.crop(x1=x1, y1=y1, x2=x1 + tw, y2=y1 + th)
    return clip_cropped

def _load_font(preferred_size: int):
    candidates = [
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/ARIAL.TTF",
        "arial.ttf",
        "Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for c in candidates:
        try:
            return ImageFont.truetype(c, preferred_size)
        except Exception:
            continue
    return ImageFont.load_default()

def render_text_image(text: str, width: int, fontsize: int = 48, padding: int = 20, wrap_chars: int = 32, bg=(0,0,0,180), fill=(255,255,255,255)):
    try:
        lines = textwrap.wrap(text, width=wrap_chars)
        font = _load_font(fontsize)

        dummy = Image.new("RGBA", (width, 10))
        draw = ImageDraw.Draw(dummy)
        line_h = max(draw.textsize(l, font=font)[1] for l in lines) if lines else fontsize
        img_h = line_h * max(1, len(lines)) + padding*2

        img = Image.new("RGBA", (width, img_h), bg)
        draw = ImageDraw.Draw(img)

        y = padding
        for l in lines:
            w, h = draw.textsize(l, font=font)
            x = (width - w)//2
            draw.text((x, y), l, font=font, fill=fill)
            y += line_h

        return img

    except Exception as e:
        print("[render_text_image] FAILED:", e)
        return Image.new("RGB", (width, 120), color=(0,0,0))

def make_caption_clip(text: str, video_size: Tuple[int,int], start: float, duration: float, fontsize: int=48, bottom_offset: int=180):
    tw, th = video_size
    wrap_chars = max(20, tw // 25)

    print(f"[caption] rendering caption (start={start}, dur={duration}) text_len={len(text)}")

    # --- 1) Render PIL image safely ---
    try:
        img = render_text_image(text, width=tw-120, fontsize=fontsize, wrap_chars=wrap_chars, padding=18)
    except Exception as e:
        print("[caption] PIL render FAILED:", e)
        img = Image.new("RGB", (tw, 120), color=(0,0,0))

    # --- 2) Convert to numpy safely ---
    try:
        arr = np.array(img).astype("uint8")
    except Exception as e:
        print("[caption] numpy conversion FAILED:", e)
        arr = np.zeros((120, tw, 3), dtype="uint8")

    # --- 3) Create ImageClip safely ---
    try:
        clip = ImageClip(arr).set_start(start).set_duration(duration)
        clip = clip.set_position(("center", th - bottom_offset - clip.h//2))
        print("[caption] clip created OK")
        return clip
    except Exception as e:
        print("[caption] ImageClip FAILED → caption skipped:", e)
        return None


def make_cta_clip(text: str, video_size: Tuple[int,int], start: float, duration: float, fontsize: int=52):
    tw, th = video_size
    try:
        img = render_text_image(text, width=min(900, tw-200), fontsize=fontsize, wrap_chars=30, padding=16, bg=(0,0,0,220))
        arr = np.array(img).astype("uint8")
        clip = ImageClip(arr).set_start(start).set_duration(duration)
        clip = clip.set_position(("center", 140))
        return clip
    except Exception as e:
        print("[CTA] FAILED:", e)
        return None

def create_short_video(source_video_path: str, plan: Dict, out_path: str, target_resolution=(1080,1920)):
    print("[video_editor] create_short_video start")
    start_time = time.time()

    src = VideoFileClip(str(source_video_path))
    tw, th = target_resolution
    segments = plan.get("segments", []) or []
    if not segments:
        raise RuntimeError("No segments provided")

    # Generate subclips
    clips = []
    base_start = float(segments[0]["start"])
    for seg in segments:
        s, e = float(seg["start"]), float(seg["end"])
        print(f"[video_editor] subclip {s} -> {e}")
        try:
            sub = src.subclip(s, e)
            sub = resize_and_center_crop(sub, target_resolution)
            clips.append(sub)
        except Exception as e:
            print("[video_editor] SUBCLIP FAILED:", e)

    if not clips:
        raise RuntimeError("No valid subclips created")

    final = clips[0] if len(clips) == 1 else concatenate_videoclips(clips, method="compose")

    # Caption clips
    caption_clips = []
    for c in plan.get("captions", []):
        start = float(c["start"])
        end = float(c["end"])
        dur = max(0.5, end - start)
        rel_start = start - base_start

        clip = make_caption_clip(c["text"], (tw,th), rel_start, dur)
        if clip:
            caption_clips.append(clip)

    # CTA
    if plan.get("cta"):
        cta_clip = make_cta_clip(plan["cta"], (tw,th), max(0, final.duration - 3), 3)
        if cta_clip:
            caption_clips.append(cta_clip)

    comp = CompositeVideoClip([final] + caption_clips, size=target_resolution)

    out_path = str(Path(out_path))
    os.makedirs(Path(out_path).parent, exist_ok=True)
    print(f"[video_editor] writing output to: {out_path}")

    # WRITE VIDEO (ffmpeg)
    try:
        comp.write_videofile(
            out_path,
            fps=30,
            codec="libx264",
            audio_codec="aac",
            threads=4,
            preset="medium",
            verbose=True,
            logger="bar"
        )
    except Exception as e:
        print("[video_editor] WRITE FAILED:", e)
        raise

    print("[video_editor] DONE:", out_path)
    return out_path
