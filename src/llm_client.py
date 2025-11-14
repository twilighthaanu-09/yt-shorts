# src/llm_client.py
import os
import json
from typing import Any, Dict, Optional
from dotenv import load_dotenv

load_dotenv()

# env reader
def _get_openai_key() -> Optional[str]:
    return os.environ.get("OPENAI_API_KEY")

# Debug helpers
def _debug_request(kind: str, payload: Dict[str, Any]):
    print(f"=== {kind} request debug ===")
    try:
        print("PAYLOAD (truncated):", json.dumps(payload)[:2000])
    except Exception:
        print("PAYLOAD (non-serializable)")
    print("===========================")

def _debug_response_text(resp_obj: Any):
    try:
        # try to show a compact preview
        txt = ""
        if isinstance(resp_obj, str):
            txt = resp_obj
        else:
            txt = json.dumps(resp_obj)[:2000]
        print("=== Response preview ===")
        print(txt)
        print("========================")
    except Exception:
        print("=== Response (non-serializable) ===")
        print(str(resp_obj)[:2000])
        print("===================================")

# --- OpenAI-based implementation ---
def call_openai(prompt_text: str, model: str = "gpt-4o-mini", max_output_tokens: int = 700, temperature: float = 0.12) -> str:
    """
    Uses OpenAI Responses API and returns a single string of output text.
    Raises helpful errors when configuration or library is missing.
    """
    openai_key = _get_openai_key()
    if not openai_key:
        raise RuntimeError("OPENAI_API_KEY not set in environment. Set it in .env or system env.")

    try:
        from openai import OpenAI
    except Exception as e:
        raise RuntimeError("openai package not installed. Run: pip install openai") from e

    client = OpenAI(api_key=openai_key)

    payload = {
        "model": model,
        "input": prompt_text,
        "max_output_tokens": int(max_output_tokens),
        "temperature": float(temperature),
    }
    _debug_request("OpenAI", payload)

    try:
        resp = client.responses.create(
            model=payload["model"],
            input=payload["input"],
            max_output_tokens=payload["max_output_tokens"],
            temperature=payload["temperature"],
        )
    except Exception as e:
        # re-raise with context
        raise RuntimeError(f"OpenAI request failed: {e}") from e

    # try extracting text in multiple common shapes
    try:
        # Some SDKs provide .output_text
        if hasattr(resp, "output_text") and resp.output_text:
            _debug_response_text(resp.output_text)
            return resp.output_text

        # else try to_dict() and traverse
        if hasattr(resp, "to_dict"):
            d = resp.to_dict()
        else:
            d = json.loads(json.dumps(resp))

        # Common shapes: d["output_text"], d["output"][0]["content"][0]["text"], d["choices"]
        if isinstance(d, dict):
            if "output_text" in d and d["output_text"]:
                _debug_response_text(d["output_text"])
                return d["output_text"]

            out = d.get("output") or d.get("outputs") or d.get("choices")
            if isinstance(out, list) and out:
                first = out[0]
                if isinstance(first, dict):
                    # try deep path: content -> text
                    content = first.get("content")
                    if isinstance(content, list):
                        for block in content:
                            if isinstance(block, dict) and "text" in block:
                                _debug_response_text(block["text"])
                                return block["text"]
                    if "text" in first and isinstance(first["text"], str):
                        _debug_response_text(first["text"])
                        return first["text"]
                elif isinstance(first, str):
                    _debug_response_text(first)
                    return first

        # fallback: stringified response
        _debug_response_text(resp)
        return str(resp)[:2000]
    except Exception as e:
        # final fallback: string repr
        _debug_response_text(resp)
        return str(resp)[:2000]


# Convenience wrapper with same name as previous unified helper
def call_llm(prompt_text: str, temperature: float = 0.12, max_tokens: int = 700, openai_model: str = "gpt-4o-mini") -> str:
    """
    Top-level helper used by the rest of the app.
    """
    return call_openai(prompt_text, model=openai_model, max_output_tokens=max_tokens, temperature=temperature)


def call_llm_text(prompt_text: str, temperature: float = 0.12, max_tokens: int = 700, openai_model: str = "gpt-4o-mini") -> str:
    """
    Alias kept so callers expecting a text-only return still work.
    """
    return call_llm(prompt_text, temperature=temperature, max_tokens=max_tokens, openai_model=openai_model)
