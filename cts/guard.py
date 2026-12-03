"""Check a draft before a medical writer sees it. No model.

Every sentence must cite at least one real source field, every number in it must trace to the fields
it cites (as written, rounded, or as a difference or percentage of two cited numbers), and words that
claim a result (significant, superior, effective, proven) need a cited p-value below 0.05.
A sentence that fails is pulled out of the document and listed in "blocked" with the reason, so the
writer sees exactly what to fix.
"""

from __future__ import annotations

from .fields import by_id
from .trace import claim_words, significant_p_cited, untraced_numbers

DOCS = ("synopsis", "lay_summary")


def sentence_problems(sent: dict, fields_by_id: dict[str, dict]) -> list[str]:
    cites = sent.get("cites") or []
    problems = []
    if not cites:
        problems.append("no citation")
    missing = [c for c in cites if c not in fields_by_id]
    if missing:
        problems.append(f"cites fields that do not exist: {', '.join(missing)}")
    cited = [fields_by_id[c] for c in cites if c in fields_by_id]
    bad = untraced_numbers(sent.get("text", ""), cited)
    if bad:
        problems.append(f"numbers not in the cited fields: {', '.join(bad)}")
    claims = claim_words(sent.get("text", ""), cited)
    if claims and not significant_p_cited(cites, fields_by_id):
        problems.append(f"'{claims[0]}' without a cited p-value below 0.05")
    return problems


def check(draft: dict, fields: list[dict]) -> dict:
    fb = by_id(fields)
    out = {k: [] for k in DOCS}
    blocked = []
    for doc in DOCS:
        for i, sent in enumerate(draft.get(doc) or []):
            probs = sentence_problems(sent, fb)
            if probs:
                blocked.append({"doc": doc, "index": i, "text": sent.get("text", ""), "cites": sent.get("cites", []), "problems": probs})
            else:
                out[doc].append(sent)
    out["blocked"] = blocked
    out["needs_writer"] = list(draft.get("needs_writer") or [])
    return out
