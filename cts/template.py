"""Baseline: a fill-in-the-blank template over the same fields, the way a results table becomes text by hand.

Accurate by construction (it copies posted values), but it reads like the registry, and it cannot judge
which comparison matters or explain anything in plain words.
"""

from __future__ import annotations

import re

from .fields import by_id


def _s(text, cites):
    return {"text": text, "cites": cites}


def draft(nct: str, fields: list[dict]) -> dict:
    fb = by_id(fields)
    syn = []
    syn.append(_s(f"This {fb['STUDY.phase']['value']} trial ({fb['STUDY.design']['value'].lower()}) studied {fb['STUDY.conditions']['value']}.", ["STUDY.phase", "STUDY.design", "STUDY.conditions"]))
    syn.append(_s(f"It enrolled {fb['STUDY.enrollment']['value']} participants.", ["STUDY.enrollment"]))
    vals = [f for f in fields if re.fullmatch(r"P1\.[A-Z]+\d+\.value", f["id"])]
    tf = fb.get("P1.timeframe", {}).get("value", "")
    title = fb.get("P1.title", {}).get("value", "the primary outcome")
    parts = [f"{f['label'].split(', ', 1)[1].split(' (')[0]}: {f['value']}" for f in vals]
    syn.append(_s(f"Primary outcome ({title}, {tf}): " + "; ".join(parts) + ".", ["P1.title", "P1.timeframe"] + [f["id"] for f in vals]))
    for f in fields:
        if re.fullmatch(r"P1\.A\d+\.p", f["id"]):
            syn.append(_s(f"{f['label'].split(': ')[0].replace('Primary outcome 1, ', '')}: p-value {f['value']}.", [f["id"]]))
    ser = [f for f in fields if re.fullmatch(r"AE\.[A-Z]+\d+\.serious", f["id"])]
    syn.append(_s("Serious adverse events: " + "; ".join(f"{f['label'].split(':')[0]} {f['value']}" for f in ser) + ".", [f["id"] for f in ser]))
    deaths = [f for f in fields if re.fullmatch(r"AE\.[A-Z]+\d+\.deaths", f["id"])]
    if deaths:
        syn.append(_s("Deaths: " + "; ".join(f"{f['label'].split(':')[0]} {f['value']}" for f in deaths) + ".", [f["id"] for f in deaths]))
    lay = [dict(s) for s in syn]
    return {"synopsis": syn, "lay_summary": lay, "needs_writer": []}
