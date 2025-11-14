# src/short_planner.py
import json
import re
from typing import List, Dict, Any, Optional
from llm_client import call_llm_text  # unified text helper that tries Gemini then OpenAI

# Config
MAX_TRANSCRIPT_CHARS = 6000   # reduce to keep prompt size reasonable; tweak as needed
FALLBACK_MAX_TOKENS = 512
DEFAULT_MAX_TOKENS = 1800

def _safe_llm_text(resp: Any) -> str:
    """
    Accepts a response returned by call_llm_text which should be text.
    If an unexpected dict is returned, try to extract useful text.
    """
    if resp is None:
        return ""

    if isinstance(resp, str):
        return resp

    # If it's a dict (some LLM clients may return dicts), try common keys:
    if isinstance(resp, dict):
        for key in ("output_text", "text", "content", "result", "response", "candidates"):
            if key in resp and resp[key]:
                v = resp[key]
                if isinstance(v, str):
                    return v
                if isinstance(v, list):
                    # join text pieces
                    pieces = []
                    for item in v:
                        if isinstance(item, str):
                            pieces.append(item)
                        elif isinstance(item, dict):
                            for inner in ("text", "content"):
                                if inner in item and isinstance(item[inner], str):
                                    pieces.append(item[inner])
                                    break
                    if pieces:
                        return "\n\n".join(pieces)
        # try a recursive search
        def find_first_string(obj):
            if isinstance(obj, str):
                return obj
            if isinstance(obj, dict):
                for v in obj.values():
                    found = find_first_string(v)
                    if found:
                        return found
            if isinstance(obj, list):
                for v in obj:
                    found = find_first_string(v)
                    if found:
                        return found
            return None
        found = find_first_string(resp)
        if found:
            return found
        try:
            return json.dumps(resp)
        except Exception:
            return str(resp)

    try:
        return str(resp)
    except Exception:
        return ""

def build_prompt(transcript: str, segments: List[Dict], target_duration: int = 45) -> str:
    # Optionally truncate transcript to avoid sending extremely large payloads
    short_transcript = transcript
    if len(transcript) > MAX_TRANSCRIPT_CHARS:
        # Try to keep the start + end context: first 60% + last 40% of the truncated window
        head = transcript[: int(MAX_TRANSCRIPT_CHARS * 0.6)]
        tail = transcript[-int(MAX_TRANSCRIPT_CHARS * 0.4) :]
        short_transcript = head + "\n\n...TRUNCATED...\n\n" + tail

    instruction = f"""
You are an assistant that converts a long-video transcript into an engaging vertical short (9:16).
Produce a JSON object ONLY, matching this schema exactly:

{{
  "title": "<short-title-50chars>",
  "hook": "<1-line hook - high curiosity, first 3 seconds>",
  "segments": [
    {{
      "start": <start_seconds>,
      "end": <end_seconds>,
      "reason": "<why this clip matters - one sentence>"
    }}
  ],
  "captions": [
    {{
      "start": <start_seconds>,
      "end": <end_seconds>,
      "text": "<caption text to display (<=90 chars)>"
    }}
  ],
  "tone": "<one-word tone suggestion e.g. 'energetic'|'inspirational'|'surprising'>",
  "thumbnail_text": "<short phrase suitable for a thumbnail (<=6 words)>",
  "cta": "<one-line call-to-action shown at the end>"
}}

Rules:
1. Be *faithful* to the transcript — do not add facts not present in the transcript.
2. Prioritize segments that create a clear, fast narrative arc (hook -> tension/insight -> payoff).
3. Total duration (sum of segment lengths) must be <= {target_duration} seconds.
4. Prefer 2-6 segments. Individual segments should be ~2-12 seconds where possible.
5. Provide captions aligned with each segment. Keep captions concise and punchy.
6. Provide a single tone word and thumbnail_text for use when publishing.
7. Return JSON only (no markdown). If you can't find a good segment, pick the clearest short quote from the transcript.
8. Use the provided auto-generated segments for accurate timestamps.

Transcript:
<TRANSCRIPT>
{short_transcript}
</TRANSCRIPT>

Auto segments JSON:
{json.dumps(segments)}

Return only JSON.
"""
    return instruction

def _extract_json_object(raw: str) -> Optional[str]:
    """
    Robustly extract the first JSON object from a string using json.JSONDecoder.
    Returns the substring that is the JSON object, or None.
    """
    if not raw:
        return None

    # Fast path: if the whole string is valid JSON, return it
    raw = raw.strip()
    try:
        json.loads(raw)
        return raw
    except Exception:
        pass

    decoder = json.JSONDecoder()
    # Find the first '{' and attempt to decode from there
    start_positions = [m.start() for m in re.finditer(r"\{", raw)]
    for start in start_positions:
        try:
            obj, idx = decoder.raw_decode(raw[start:])
            absolute_end = start + idx
            candidate = raw[start:absolute_end]
            json.loads(candidate)
            return candidate
        except Exception:
            continue

    # fallback: try to find matching braces heuristically (last resort)
    m = re.search(r'(\{.*\})', raw, flags=re.S)
    if m:
        try:
            json.loads(m.group(1))
            return m.group(1)
        except Exception:
            return m.group(1)
    return None

def _repair_json_string(js: str) -> str:
    """
    Attempt small repairs commonly needed (trailing commas, unescaped control chars).
    """
    if js is None:
        return js
    repaired = js
    repaired = re.sub(r",\s*}", "}", repaired)
    repaired = re.sub(r",\s*]", "]", repaired)
    # remove non-printable characters that may break JSON
    repaired = re.sub(r"[\x00-\x1f]+", " ", repaired)
    return repaired

def _ensure_segments_within_duration(parsed: Dict, target_duration: int) -> Dict:
    """
    Ensure the sum of (end-start) for segments is <= target_duration.
    If it exceeds, drop trailing segments until within limit.
    """
    segs = parsed.get("segments", [])
    if not segs:
        return parsed

    durations = []
    for s in segs:
        try:
            start = float(s.get("start", 0))
            end = float(s.get("end", start))
        except Exception:
            start = float(s.get("start", 0) or 0)
            end = float(s.get("end", start) or start)
        durations.append(max(0.0, end - start))

    total = sum(durations)
    if total <= target_duration:
        for s in segs:
            s["start"] = float(s["start"])
            s["end"] = float(s["end"])
        parsed["segments"] = segs
        return parsed

    kept = []
    kept_total = 0.0
    for s, d in zip(segs, durations):
        if kept_total + d <= target_duration:
            s["start"] = float(s["start"])
            s["end"] = float(s["end"])
            kept.append(s)
            kept_total += d
        else:
            remaining = target_duration - kept_total
            if remaining > 1.0:
                new_end = float(s["start"]) + remaining
                kept.append({"start": float(s["start"]), "end": new_end, "reason": s.get("reason", "")})
                kept_total += remaining
            break

    parsed["segments"] = kept
    return parsed

def extract_json(raw: str) -> str:
    """
    Compatibility wrapper kept for callers expecting a string result.
    Returns either the JSON substring or the original raw text (best-effort).
    """
    obj = _extract_json_object(raw)
    if obj:
        return obj
    return raw

# --- Local auto planner fallback (creates minimal plan from provided auto segments) ---
def auto_plan_from_segments(segments: List[Dict], transcript: str, target_duration: int = 45) -> Dict:
    plan = {
        "title": "Auto short",
        "hook": (transcript.splitlines()[0][:120] if transcript else "Watch this"),
        "segments": [],
        "captions": [],
        "tone": "informative",
        "thumbnail_text": "Watch Now",
        "cta": "Watch full video"
    }
    segs = sorted(segments, key=lambda s: float(s.get("start", 0)))
    total = 0.0
    for s in segs:
        start = float(s.get("start", 0))
        end = float(s.get("end", start + 3))
        dur = max(0.5, end - start)
        if total + dur > target_duration:
            remaining = target_duration - total
            if remaining >= 1.0:
                end = start + remaining
                dur = remaining
            else:
                break
        plan["segments"].append({"start": start, "end": end, "reason": s.get("reason", "") or "Highlight"})
        snippet = s.get("snippet") if isinstance(s, dict) else ""
        plan["captions"].append({"start": start, "end": end, "text": (snippet or "")[:90]})
        total += dur
        if total >= target_duration:
            break
    if not plan["segments"]:
        plan["segments"] = [{"start": 0.0, "end": min(3.0, target_duration), "reason": "intro"}]
        plan["captions"] = [{"start": 0.0, "end": min(3.0, target_duration), "text": plan["hook"][:90]}]
    return plan

def plan_short_from_transcript(transcript: str, segments: List[Dict], target_duration: int = 45) -> Dict:
    prompt = build_prompt(transcript, segments, target_duration)

    # call the unified LLM text helper (tries Gemini then OpenAI)
    try:
        raw_text = call_llm_text(prompt, temperature=0.12, max_tokens=DEFAULT_MAX_TOKENS)
    except Exception as e:
        print(f"LLM call failed: {e}. Using local auto-plan fallback.")
        return auto_plan_from_segments(segments, transcript, target_duration)

    text = _safe_llm_text(raw_text)

    # Try to extract JSON
    js = _extract_json_object(text)
    if not js:
        fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, flags=re.S)
        if fenced:
            js = fenced.group(1)

    if not js:
        candidate = _repair_json_string(text)
        try:
            parsed = json.loads(candidate)
        except Exception:
            try:
                repaired = _repair_json_string(text)
                parsed = json.loads(repaired)
            except Exception:
                # fallback to local auto plan if parsing failed
                print("Failed to parse LLM output. Falling back to auto-plan.")
                return auto_plan_from_segments(segments, transcript, target_duration)
    else:
        try:
            repaired = _repair_json_string(js)
            parsed = json.loads(repaired)
        except Exception as e:
            try:
                repaired2 = _repair_json_string(js)
                parsed = json.loads(repaired2)
            except Exception as e2:
                print("Failed to parse LLM JSON output. Exception:", e2)
                return auto_plan_from_segments(segments, transcript, target_duration)

    # Ensure segments and captions are present; if empty, use auto planner
    parsed = _ensure_segments_within_duration(parsed, target_duration)
    if not parsed.get("segments"):
        print("Plan returned zero segments — using auto-plan fallback.")
        return auto_plan_from_segments(segments, transcript, target_duration)

    # Normalize captions times to floats if present
    for c in parsed.get("captions", []):
        try:
            c["start"] = float(c.get("start", 0))
            c["end"] = float(c.get("end", c.get("start", 0)))
        except Exception:
            c["start"] = float(c.get("start", 0) or 0)
            c["end"] = float(c.get("end", c.get("start", 0) or 0))

    return parsed
