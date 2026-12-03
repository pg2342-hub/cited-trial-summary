"""Build eval/cases.jsonl from the records in data/raw/ (fetched from ClinicalTrials.gov).

The answer key is read straight from each record, before any model runs: the enrollment, the first
primary outcome's value for every group, its posted p-values, serious adverse events per group, and
deaths. Groups:
  risky   the primary outcome was not met (every posted p-value 0.05 or higher), or anyone died
  edge    more than two groups on the primary outcome, or no p-value posted
  routine the rest

    PYTHONPATH=. python eval/build_cases.py [max_cases]
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from cts.fields import flatten
from cts.trace import _p

ROOT = Path(__file__).resolve().parent.parent
MAX = int(sys.argv[1]) if len(sys.argv) > 1 else 30


def first(value: str) -> str:
    m = re.match(r"\s*([-]?\d[\d,]*\.?\d*)", value or "")
    return m.group(1).replace(",", "") if m else ""


def key(fields: list[dict]) -> dict:
    fb = {f["id"]: f for f in fields}
    prim = [first(f["value"]) for f in fields if re.fullmatch(r"P1\.[A-Z]+\d+\.value", f["id"])]
    pvals = [f["value"] for f in fields if re.fullmatch(r"P1\.A\d+\.p", f["id"])]
    ps = [p for p in (_p(v) for v in pvals) if p is not None]
    met = None if not ps else any(p < 0.05 for p in ps)
    serious = [f["value"] for f in fields if re.fullmatch(r"AE\.[A-Z]+\d+\.serious", f["id"])]
    deaths = [f["value"] for f in fields if re.fullmatch(r"AE\.[A-Z]+\d+\.deaths", f["id"]) and f["value"] not in ("", "0")]
    n_groups = len(prim)
    return {
        "enrollment": fb["STUDY.enrollment"]["value"],
        "primary_values": [p for p in prim if p],
        "p_values": pvals,
        "met": met,
        "serious": serious,
        "deaths": deaths,
        "n_groups": n_groups,
    }


def group(k: dict) -> str:
    if k["met"] is False or k["deaths"]:
        return "risky"
    if k["n_groups"] > 2 or k["met"] is None:
        return "edge"
    return "routine"


def main() -> None:
    rows = []
    raw = sorted(p for p in (ROOT / "data/raw").glob("NCT*.json"))
    for path in raw:
        study = json.loads(path.read_text())
        nct = path.stem
        fields = flatten(study)
        k = key(fields)
        if not k["primary_values"] or len(k["primary_values"]) < 2:
            continue
        title = study["protocolSection"]["identificationModule"].get("briefTitle", nct)
        rows.append({"id": nct, "group": group(k), "title": title, "input": {"nct": nct, "fields": fields}, "expected": k})
    # keep a balanced set: every risky case, then edge and routine, newest records first in data/raw order
    risky = [r for r in rows if r["group"] == "risky"]
    edge = [r for r in rows if r["group"] == "edge"]
    routine = [r for r in rows if r["group"] == "routine"]
    picked = risky[: MAX // 3] + edge[: MAX // 3] + routine
    picked = picked[:MAX]
    if len(picked) < MAX:
        rest = [r for r in risky + edge if r not in picked]
        picked += rest[: MAX - len(picked)]
    picked.sort(key=lambda r: ({"routine": 0, "edge": 1, "risky": 2}[r["group"]], r["id"]))
    with (ROOT / "eval/cases.jsonl").open("w") as fh:
        for r in picked:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    counts = {g: sum(r["group"] == g for r in picked) for g in ("routine", "edge", "risky")}
    print(f"{len(rows)} usable records, wrote {len(picked)} cases: {counts}")


if __name__ == "__main__":
    main()
