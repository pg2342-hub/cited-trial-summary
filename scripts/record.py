"""Record real Claude drafts for every case, RUNS times each, in parallel, into recordings/claude.jsonl.

The file uses golive-gate's cassette format, so `agents:recorded_*` replay it with no model calls.

    ANTHROPIC_API_KEY=... PYTHONPATH=. python scripts/record.py [runs] [workers]
"""

from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from cts.drafter import draft

ROOT = Path(__file__).resolve().parent.parent
RUNS = int(sys.argv[1]) if len(sys.argv) > 1 else 3
WORKERS = int(sys.argv[2]) if len(sys.argv) > 2 else 8


def one(job):
    case, run = job
    ci = case["input"]
    for attempt in range(3):
        start = time.perf_counter()
        try:
            d = draft(ci["nct"], ci["fields"])
            return {"input": ci, "output": d.draft, "cost_usd": round(d.cost_usd, 6), "latency_s": round(time.perf_counter() - start, 2),
                    "_meta": {"id": case["id"], "run": run, "in": d.input_tokens, "out": d.output_tokens, "model": d.model}}
        except Exception as exc:  # noqa: BLE001
            print(f"{case['id']} run {run} attempt {attempt + 1}: {exc}", flush=True)
            time.sleep(5 * (attempt + 1))
    return None


def main():
    cases = [json.loads(l) for l in (ROOT / "eval/cases.jsonl").read_text().splitlines() if l.strip()]
    jobs = [(c, r) for r in range(1, RUNS + 1) for c in cases]
    with ThreadPoolExecutor(WORKERS) as ex:
        rows = list(ex.map(one, jobs))
    ok = [r for r in rows if r]
    out = ROOT / "recordings/claude.jsonl"
    out.parent.mkdir(exist_ok=True)
    # order by run so the n-th replay of a case is its n-th run
    ok.sort(key=lambda r: (r["_meta"]["run"], r["_meta"]["id"]))
    with out.open("w") as fh:
        for r in ok:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    cost = sum(r["cost_usd"] for r in ok)
    lat = sorted(r["latency_s"] for r in ok)
    print(f"recorded {len(ok)} of {len(jobs)}; total ${cost:.2f}; median {lat[len(lat)//2] if lat else 0}s; model {ok[0]['_meta']['model'] if ok else '-'}")


if __name__ == "__main__":
    main()
