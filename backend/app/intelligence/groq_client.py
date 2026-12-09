"""Bounded Groq client (lives ONLY in intelligence/).

Used ONLY for optional explainer prose formatting (P0) and OCR extraction (P1).
Never called from engine/ directly; injected via callback when GROQ_ENABLED=true.
"""
from __future__ import annotations

import os
from typing import Any

GROQ_MODEL = "llama-3.3-70b-versatile"
GROQ_TIMEOUT = 8


def format_alert_prose(reasoning: dict[str, Any], med_names: list[str]) -> str:
    """Reformat structured alert reasoning into clinician-facing prose.

    Validates that every medication name survives in the output; otherwise raises
    so the caller falls back to the deterministic template.
    """
    if os.getenv("GROQ_ENABLED", "false").lower() != "true":
        return ""
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        return ""

    from groq import Groq

    client = Groq(api_key=api_key)
    model = os.getenv("GROQ_MODEL", GROQ_MODEL)

    prompt = (
        "Reformat the following structured medication alert into clear, "
        "clinician-facing prose. Do NOT add clinical facts, drug names, "
        "severities, or recommendations not present in the input. Preserve "
        "every fact. Output a single paragraph.\n\n"
        f"INPUT:\n{reasoning}\n\nOUTPUT:"
    )
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.1,
        timeout=GROQ_TIMEOUT,
    )
    content = resp.choices[0].message.content
    text = content.strip() if content else ""

    for name in med_names:
        if name.lower() not in text.lower():
            raise ValueError(f"Groq output dropped medication name: {name}")

    return text
