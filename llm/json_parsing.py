"""Defensive JSON extraction for local-model output.

Llama 3.1 is asked for JSON and usually complies, but "usually" is not a contract: it
routinely wraps the object in a markdown fence, prefixes it with "Sure! Here is the JSON:",
or adds a closing remark. Rather than fight that with prompt engineering, parse tolerantly
and let the caller fall back when parsing fails.

Returns None on anything unparseable - never raises, because a malformed model response must
degrade a screening run, not break it.
"""
from __future__ import annotations

import json
from typing import Any


def extract_json(raw: Any) -> dict | None:
    """Pulls the first JSON object out of a model response. None if there isn't one."""
    if raw is None:
        return None

    text = raw if isinstance(raw, str) else str(raw)

    # Fast path: the whole response is already valid JSON.
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except (json.JSONDecodeError, TypeError):
        pass

    # Slow path: slice from the first brace to the last and retry. This handles both
    # markdown fences and surrounding prose in one step, without regex.
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None

    try:
        parsed = json.loads(text[start : end + 1])
    except (json.JSONDecodeError, TypeError):
        return None
    return parsed if isinstance(parsed, dict) else None
