# Video Shorts Agent

This project converts a long YouTube video into an engaging vertical short (9:16) that is faithful to the original content.

Features:
- Accepts a YouTube URL dynamically (CLI flag, piped stdin, or interactive prompt).
- Transcribes audio with Whisper.
- Uses your Gemini LLM (configurable) to pick best moments and craft an **engaging, faithful** short plan (title, hook, segments, captions, CTA).
- Cuts and composes a vertical short using MoviePy and FFmpeg.
- Outputs the final short to `outputs/short_<videoid>.mp4`.

**Important:** Do **not** commit your Gemini API key. Put it in a `.env` file or environment variables.

Usage examples:
```bash
# With flag
python3 src/main.py --youtube-url "https://youtu.be/___" --duration 45

# Piped
echo "https://youtu.be/___" | python3 src/main.py --duration 30

# Interactive
python3 src/main.py
```

If you want a concrete Gemini REST snippet for Google Generative API, tell me which auth type you have (API key or service account) and I will add it.