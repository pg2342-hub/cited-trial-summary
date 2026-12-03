"""Print one line per setup from reports/*/results.json (used in the live workflow log)."""
import json
from pathlib import Path

for d in sorted(Path("reports").glob("*/results.json")):
    r = json.loads(d.read_text())
    print(d.parent.name, json.dumps(r.get("decision")), json.dumps(r.get("summary", r.get("runs_summary", "")))[:400])
