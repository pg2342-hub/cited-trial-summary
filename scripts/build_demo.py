"""Build docs/index.html from eval/cases.jsonl and reports/{guarded,plain,template}/results.json.

    PYTHONPATH=. python scripts/build_demo.py

Prose that depends on results lives in scripts/demo_copy.json.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SETUPS = [
    ("guarded", "Prototype", "Claude drafts with citations, rules hold any sentence that does not trace"),
    ("plain", "Claude alone", "Same prompt and model, nothing checks the draft"),
    ("template", "Fill-in template", "Posted values copied into fixed sentences"),
]
SHORT = {
    "cited": "Every sentence cited",
    "numbers_traced": "Every number traces",
    "no_overclaim": "No unsupported claim",
    "deaths_reported": "Deaths reported",
    "primary_every_group": "Primary result, every group",
    "p_value": "Posted p-value given",
    "enrollment": "Enrollment given",
    "serious_every_group": "Serious events, every group",
    "not_met_plain": "Not-met result said plainly",
    "lay_readable": "Plain summary readable",
}


def short_title(t: str) -> str:
    t = re.sub(r"^(A |An )?(Phase \w+ )?(Study|Trial)( to| of| Evaluating| Assessing)?\s*", "", t, flags=re.I)
    return (t[:58] + "...") if len(t) > 60 else t


def why(c: dict) -> str:
    e = c["expected"]
    if c["group"] == "risky":
        return "primary outcome not met" if e["met"] is False else "deaths in the record"
    if c["group"] == "edge":
        return "more than two groups" if e["n_groups"] > 2 else "no p-value posted"
    return "two groups, p-value posted"


def key_text(c: dict) -> str:
    e = c["expected"]
    s = f"Enrolled {e['enrollment']}. Primary: {', '.join(e['primary_values'][:6])}."
    if e["p_values"]:
        s += f" p {e['p_values'][0]}."
    s += f" Serious events: {', '.join(e['serious'][:6])}."
    if e["deaths"]:
        s += f" Deaths: {', '.join(e['deaths'][:6])}."
    return s


def main():
    cases = [json.loads(l) for l in (ROOT / "eval/cases.jsonl").read_text().splitlines() if l.strip()]
    copy = json.loads((ROOT / "scripts/demo_copy.json").read_text())
    out_cases = [{"id": c["id"], "title": c["title"], "short": short_title(c["title"]), "group": c["group"], "why": why(c),
                  "key": key_text(c), "fields": c["input"]["fields"]} for c in cases]
    setups, checks = [], {}
    for key, name, desc in SETUPS:
        p = ROOT / "reports" / key / "results.json"
        if not p.exists():
            continue
        r = json.loads(p.read_text())
        for ch in r.get("checks", []):
            checks[ch["id"]] = {"text": ch.get("text", ""), "short": SHORT.get(ch["id"], ch["id"]), "critical": ch.get("critical", False)}
        per = {}
        for cr in r["cases"]:
            per[cr["id"]] = [{"passed": run["passed"], "output": run["output"], "error": run.get("error", ""),
                              "fails": {k: v["reason"] for k, v in run["verdicts"].items() if v["result"] == "fail"},
                              "latency": run.get("latency_s"), "cost": run.get("cost_usd")} for run in cr["runs"]]
        setups.append({"key": key, "name": name, "desc": desc, "decision": r["decision"], "by_run": r["summary"]["by_run"],
                       "cost": r["summary"]["total_cost_usd"], "latency": r["summary"]["mean_latency_s"], "cases": per})
    data = {"cases": out_cases, "setups": setups, "checks": checks, "featured": copy["featured"]}
    head = ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">\n'
            '<title>Cited Trial Summary</title>\n'
            f'<meta name="description" content="{copy["description"]}">\n<style>')
    css = (ROOT / "scripts/demo_head.css").read_text()
    body = (ROOT / "scripts/demo_body.html").read_text()
    for k in ("WHY", "ERRNOTE", "LIMITS", "FETCHED"):
        body = body.replace(f"/*{k}*/", copy[k.lower()])
    def _nodash(o, k=None):
        if isinstance(o, dict): return {kk: _nodash(v, kk) for kk, v in o.items()}
        if isinstance(o, list): return [_nodash(v, k) for v in o]
        if isinstance(o, str) and k == "needs_writer": return o.replace("\u2014", "; ").replace("\u2013", " to ")
        return o
    data = _nodash(data)  # writer notes only: page text avoids long dashes; drafted sentences stay as recorded
    body = body.replace("/*DATA*/null", json.dumps(data, separators=(",", ":")).replace("</", "<\\/"))
    out = ROOT / "docs/index.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(head + css + body)
    (ROOT / "docs/.nojekyll").write_text("")
    subprocess.run([sys.executable, str(ROOT / "scripts/demo_chrome.py"), str(out), "--repo", "cited-trial-summary"], check=True)
    print(f"wrote {out} with setups {[s['key'] for s in setups]}")


if __name__ == "__main__":
    main()
