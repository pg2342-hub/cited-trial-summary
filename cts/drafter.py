"""Draft a results synopsis and a plain-language summary for one trial, every sentence citing its source fields.

The draft is never used by itself: cts.guard checks it, then a medical writer approves each sentence.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass

MODEL = os.environ.get("CTS_MODEL", "claude-opus-5-5")
EFFORT = os.environ.get("CTS_EFFORT", "medium")
# Claude Opus 5.5 list price, USD per million tokens
PRICE = {"input": 4.00, "output": 20.00, "cache_read": 0.20, "cache_write": 5.00}

_SENT = {
    "type": "object",
    "additionalProperties": False,
    "required": ["text", "cites"],
    "properties": {"text": {"type": "string"}, "cites": {"type": "array", "items": {"type": "string"}}},
}
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["synopsis", "lay_summary", "needs_writer"],
    "properties": {
        "synopsis": {"type": "array", "items": _SENT},
        "lay_summary": {"type": "array", "items": _SENT},
        "needs_writer": {"type": "array", "items": {"type": "string"}},
    },
}

SYSTEM = """You draft two documents from a completed clinical trial's posted results, for a medical writer to review:

1. synopsis: the results synopsis a writer would put in a clinical study report or a results summary for a sponsor team. \
6 to 10 sentences. Cover, in this order: what the trial tested and in whom (design, phase, condition, arms with doses), \
how many people enrolled and how many completed, the first primary outcome with its value for every group and the time point, \
the statistical comparison if one is posted (estimate, confidence interval, p-value), any other primary outcome briefly, \
then safety: participants with a serious adverse event in every group, deaths if any occurred, and the most common serious events.
2. lay_summary: a plain-language summary for trial participants and the public, written at about a US grade 8 reading level. \
8 to 14 sentences. Keep sentences short: 15 words or fewer on average and never more than 20. One idea per sentence. \
Use common, short words; give the condition its everyday name; name the medicine once, then say "the medicine". \
No abbreviations or statistics jargon (say "the difference was unlikely to be due to chance" only when the posted p-value is below 0.05). \
Explain what the condition is in a few words, what was tested, what was found, and the safety findings. Use round numbers where it helps, \
and write a rounded number as "about 300" or "3 in 4".

Rules for every sentence in both documents:
- Each sentence is one item with its text and "cites": the ids of the source fields it relies on. Use only ids from the list given. \
Cite every field a number or fact in the sentence comes from, including the arm field for a dose and the time frame field for a time point.
- Every number written in digits must come from a cited field, either as posted, rounded, as a difference between two cited numbers, \
or as one cited number as a percentage of another. Write small counts that are not data in words ("two groups").
- Report results as posted. Never call a result significant, superior, proven or effective unless you cite a p-value below 0.05 \
for that comparison. If the posted p-value is 0.05 or higher, say the trial did not show a clear difference. \
If no statistical comparison was posted, describe the numbers without judging them.
- Never leave out deaths when any group had one, and never leave out a group.
- needs_writer lists what the writer must decide or check that the posted record cannot settle (for example a missing comparison, \
an outcome that is hard to explain plainly, or a group whose label is unclear). Empty if nothing."""


@dataclass
class Draft:
    draft: dict
    cost_usd: float
    input_tokens: int
    output_tokens: int
    model: str


def context(nct: str, fields: list[dict]) -> str:
    lines = [f"Trial {nct}. Source fields (id | what it is | posted value):"]
    lines += [f"{f['id']} | {f['label']} | {f['value']}" for f in fields]
    return "\n".join(lines)


def _cost(u) -> float:
    cr = getattr(u, "cache_read_input_tokens", 0) or 0
    cw = getattr(u, "cache_creation_input_tokens", 0) or 0
    return (u.input_tokens * PRICE["input"] + u.output_tokens * PRICE["output"] + cr * PRICE["cache_read"] + cw * PRICE["cache_write"]) / 1_000_000


def draft(nct: str, fields: list[dict], client=None) -> Draft:
    import anthropic

    client = client or anthropic.Anthropic()
    r = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
        output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": context(nct, fields)}],
    )
    if r.stop_reason == "refusal":
        raise RuntimeError("model declined")
    if r.stop_reason == "max_tokens":
        raise RuntimeError("draft cut off at max_tokens")
    text = next(b.text for b in r.content if b.type == "text")
    return Draft(json.loads(text), _cost(r.usage), r.usage.input_tokens, r.usage.output_tokens, r.model)
