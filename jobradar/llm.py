from __future__ import annotations

import json
import os

_SYSTEM = (
    "You are a strict job-matching filter for a job seeker. Given the seeker's "
    "criteria and one job posting, decide whether it matches. Reply with ONLY a "
    'compact JSON object: {"match": true|false, "reason": "<=14 words"}. '
    "No prose, no code fence."
)

_client = None


def available(llm_cfg) -> bool:
    return bool(llm_cfg.get("enabled", True)) and bool(os.environ.get("ANTHROPIC_API_KEY"))


def _get_client():
    global _client
    if _client is None:
        from anthropic import Anthropic  # imported lazily; optional dependency
        _client = Anthropic()
    return _client


def classify(job, criteria: str, model: str, max_desc: int = 2200):
    """Return (match: bool, reason: str). On any error, default to match=True so
    nothing is silently dropped (the rule layer already filtered)."""
    desc = (job.description or "")[:max_desc]
    user = (
        f"CRITERIA:\n{criteria}\n\n"
        f"POSTING:\n"
        f"Title: {job.title}\n"
        f"Company: {job.company}\n"
        f"Location: {job.location or '(unspecified)'}\n"
        f"Remote flag: {job.remote}\n\n"
        f"Description:\n{desc}"
    )
    try:
        msg = _get_client().messages.create(
            model=model,
            max_tokens=80,
            system=_SYSTEM,
            messages=[{"role": "user", "content": user}],
        )
        text = "".join(
            b.text for b in msg.content if getattr(b, "type", "") == "text"
        ).strip()
        text = text[text.find("{"): text.rfind("}") + 1]
        d = json.loads(text)
        return bool(d.get("match")), str(d.get("reason", ""))[:120]
    except Exception as e:
        return True, f"llm-error ({type(e).__name__}); kept on rules"
