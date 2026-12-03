"""Pull completed AbbVie trials with posted results from the ClinicalTrials.gov API (v2) into data/raw/.

    python scripts/fetch_studies.py            # runs in GitHub Actions (fetch.yml); needs network

Selection, in order: AbbVie is the lead sponsor, the study is interventional, completed, phase 2 or 3,
has posted results, and its first primary outcome compares at least two groups. Newest results first.
"""

from __future__ import annotations

import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://clinicaltrials.gov/api/v2/studies"
OUT = Path(__file__).resolve().parent.parent / "data" / "raw"
WANT = int(sys.argv[1]) if len(sys.argv) > 1 else 60


def get(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "cited-trial-summary/0.1 (research demo)"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as exc:  # noqa: BLE001
            if attempt == 3:
                raise
            print(f"retry {attempt + 1}: {exc}")
            time.sleep(2 ** attempt)
    raise RuntimeError("unreachable")


def listing():
    params = {
        "query.lead": "AbbVie",
        "filter.overallStatus": "COMPLETED",
        "aggFilters": "results:with,studyType:int",
        "sort": "ResultsFirstPostDate:desc",
        "pageSize": "100",
        "fields": "NCTId,BriefTitle,Phase,LeadSponsorName,ResultsFirstPostDate",
    }
    token = None
    while True:
        q = dict(params)
        if token:
            q["pageToken"] = token
        page = get(f"{API}?{urllib.parse.urlencode(q)}")
        yield from page.get("studies", [])
        token = page.get("nextPageToken")
        if not token:
            return


def usable(study: dict) -> bool:
    sp = study.get("protocolSection", {}).get("sponsorCollaboratorsModule", {})
    if "abbvie" not in sp.get("leadSponsor", {}).get("name", "").lower():
        return False
    phases = study.get("protocolSection", {}).get("designModule", {}).get("phases", [])
    if not {"PHASE2", "PHASE3"} & set(phases):
        return False
    rs = study.get("resultsSection", {})
    oms = [o for o in rs.get("outcomeMeasuresModule", {}).get("outcomeMeasures", []) if o.get("type") == "PRIMARY"]
    if not oms or len(oms[0].get("groups", [])) < 2:
        return False
    if not rs.get("adverseEventsModule", {}).get("eventGroups"):
        return False
    # the first primary outcome must carry numbers for every group
    meas = [m for c in oms[0].get("classes", []) for cat in c.get("categories", []) for m in cat.get("measurements", [])]
    return len(meas) >= 2


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    kept, seen = 0, 0
    index = []
    for row in listing():
        nct = row["protocolSection"]["identificationModule"]["nctId"]
        seen += 1
        study = get(f"{API}/{nct}")
        time.sleep(0.3)
        if not usable(study):
            continue
        (OUT / f"{nct}.json").write_text(json.dumps(study, indent=1))
        index.append({"nct": nct, "title": row["protocolSection"]["identificationModule"].get("briefTitle")})
        kept += 1
        print(f"kept {nct} ({kept}/{WANT})")
        if kept >= WANT:
            break
    (OUT / "index.json").write_text(json.dumps({"fetched_utc": time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime()), "seen": seen, "kept": index}, indent=1))
    print(f"seen {seen}, kept {kept}")


if __name__ == "__main__":
    main()
