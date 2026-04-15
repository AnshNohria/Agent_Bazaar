"""LLM response parsing utilities."""

from __future__ import annotations

import json
import re


def parse_llm_json(text: str) -> dict:
    """Extract a JSON object from an LLM response.

    Handles bare JSON, markdown-fenced JSON, and JSON embedded in prose.
    """
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if match:
        return json.loads(match.group(1))
    match = re.search(r"\{[^{}]*\}", text, re.DOTALL)
    if match:
        return json.loads(match.group(0))
    raise ValueError(f"Could not parse JSON from LLM response: {text[:200]}")
