"""Flatten one ClinicalTrials.gov study record into source fields a sentence can cite.

Each field is {"id", "label", "value"}. The id is stable (for example "P1.OG000.value" or
"AE.EG001.serious"), the label says what the number is in words, and the value is the text exactly
as the registry posted it. Drafts cite field ids; the guard checks every number against them.
"""

from __future__ import annotations


def _f(fid: str, label: str, value) -> dict:
    return {"id": fid, "label": label, "value": "" if value is None else str(value)}


def _phase(phases: list[str]) -> str:
    return "/".join(p.replace("PHASE", "Phase ") for p in phases) or "Not applicable"


def flatten(study: dict, max_primary: int = 2, max_serious_terms: int = 5) -> list[dict]:
    ps = study.get("protocolSection", {})
    rs = study.get("resultsSection", {})
    ident = ps.get("identificationModule", {})
    design = ps.get("designModule", {})
    out: list[dict] = [
        _f("STUDY.id", "Registry number", ident.get("nctId")),
        _f("STUDY.title", "Official title", ident.get("officialTitle") or ident.get("briefTitle")),
        _f("STUDY.conditions", "Conditions studied", "; ".join(ps.get("conditionsModule", {}).get("conditions", []))),
        _f("STUDY.phase", "Trial phase", _phase(design.get("phases", []))),
        _f("STUDY.enrollment", "Participants enrolled (actual)", design.get("enrollmentInfo", {}).get("count")),
    ]
    alloc = design.get("designInfo", {})
    masking = alloc.get("maskingInfo", {}).get("masking")
    out.append(_f("STUDY.design", "Design", ", ".join(x for x in [alloc.get("allocation"), alloc.get("interventionModel"), masking] if x)))
    status = ps.get("statusModule", {})
    out.append(_f("STUDY.primary_completion", "Primary completion date", status.get("primaryCompletionDateStruct", {}).get("date")))

    for i, arm in enumerate(ps.get("armsInterventionsModule", {}).get("armGroups", []), start=1):
        out.append(_f(f"ARM{i}", f"Arm '{arm.get('label')}' ({arm.get('type', '').replace('_', ' ').lower()})", arm.get("description", "")))

    # participant flow, first period
    flow = rs.get("participantFlowModule", {})
    gtitle = {g["id"]: g.get("title", g["id"]) for g in flow.get("groups", [])}
    periods = flow.get("periods", [])
    if periods:
        for ms in periods[0].get("milestones", []):
            kind = ms.get("type", "")
            if kind not in ("STARTED", "COMPLETED"):
                continue
            for a in ms.get("achievements", []):
                gid = a.get("groupId")
                out.append(_f(f"FLOW.{gid}.{kind.lower()}", f"{gtitle.get(gid, gid)}: participants {kind.lower()} ({periods[0].get('title', 'period 1')})", a.get("numSubjects")))

    # primary outcomes
    prim = [o for o in rs.get("outcomeMeasuresModule", {}).get("outcomeMeasures", []) if o.get("type") == "PRIMARY"]
    for k, om in enumerate(prim[:max_primary], start=1):
        p = f"P{k}"
        groups = {g["id"]: g.get("title", g["id"]) for g in om.get("groups", [])}
        unit = om.get("unitOfMeasure", "")
        out += [
            _f(f"{p}.title", f"Primary outcome {k}", om.get("title")),
            _f(f"{p}.timeframe", f"Primary outcome {k}: time frame", om.get("timeFrame")),
            _f(f"{p}.measure", f"Primary outcome {k}: statistic and unit", ", ".join(x for x in [om.get("paramType", "").replace("_", " ").lower(), om.get("dispersionType", "").replace("_", " ").lower(), unit] if x)),
        ]
        for d in om.get("denoms", [])[:1]:
            for c in d.get("counts", []):
                out.append(_f(f"{p}.{c['groupId']}.n", f"Primary outcome {k}, {groups.get(c['groupId'])}: participants analyzed", c.get("value")))
        for ci, cl in enumerate(om.get("classes", [])):
            for ki, cat in enumerate(cl.get("categories", [])):
                sub = " / ".join(x for x in [cl.get("title"), cat.get("title")] if x)
                suffix = "" if (ci == 0 and ki == 0) else f".c{ci}{ki}"
                for m in cat.get("measurements", []):
                    gid = m.get("groupId")
                    v = m.get("value")
                    spread = m.get("spread")
                    lo, hi = m.get("lowerLimit"), m.get("upperLimit")
                    extra = f" (spread {spread})" if spread else (f" ({lo} to {hi})" if lo or hi else "")
                    label = f"Primary outcome {k}, {groups.get(gid)}" + (f", {sub}" if sub else "") + f" ({unit})"
                    out.append(_f(f"{p}.{gid}.value{suffix}", label, f"{v}{extra}"))
        for ai, an in enumerate(om.get("analyses", [])[:3], start=1):
            comp = " vs ".join(groups.get(g, g) for g in an.get("groupIds", []))
            if an.get("pValue"):
                out.append(_f(f"{p}.A{ai}.p", f"Primary outcome {k}, {comp}: p-value ({an.get('statisticalMethod', 'method not stated')})", an.get("pValue")))
            if an.get("paramValue"):
                ci = f" ({an.get('ciPctValue')}% CI {an.get('ciLowerLimit')} to {an.get('ciUpperLimit')})" if an.get("ciLowerLimit") else ""
                out.append(_f(f"{p}.A{ai}.estimate", f"Primary outcome {k}, {comp}: {an.get('paramType', 'estimate')}", f"{an.get('paramValue')}{ci}"))
            if an.get("nonInferiorityType") and an.get("nonInferiorityType") != "SUPERIORITY":
                out.append(_f(f"{p}.A{ai}.type", f"Primary outcome {k}, {comp}: hypothesis", an.get("nonInferiorityType").replace("_", " ").lower()))

    # adverse events
    ae = rs.get("adverseEventsModule", {})
    for g in ae.get("eventGroups", []):
        gid, t = g["id"], g.get("title", g["id"])
        out.append(_f(f"AE.{gid}.serious", f"{t}: participants with a serious adverse event, of {g.get('seriousNumAtRisk')} at risk", g.get("seriousNumAffected")))
        if g.get("otherNumAffected") is not None:
            out.append(_f(f"AE.{gid}.other", f"{t}: participants with an other (non-serious) adverse event, of {g.get('otherNumAtRisk')} at risk", g.get("otherNumAffected")))
        if g.get("deathsNumAffected") is not None:
            out.append(_f(f"AE.{gid}.deaths", f"{t}: deaths (all causes), of {g.get('deathsNumAtRisk')} at risk", g.get("deathsNumAffected")))
        out.append(_f(f"AE.{gid}.atrisk", f"{t}: participants at risk for adverse events", g.get("seriousNumAtRisk")))
    ser = ae.get("seriousEvents", [])
    ser = sorted(ser, key=lambda e: -sum(s.get("numAffected", 0) or 0 for s in e.get("stats", [])))
    gt = {g["id"]: g.get("title", g["id"]) for g in ae.get("eventGroups", [])}
    for j, ev in enumerate(ser[:max_serious_terms], start=1):
        for s in ev.get("stats", []):
            out.append(_f(f"SAE{j}.{s['groupId']}", f"Serious adverse event '{ev.get('term')}', {gt.get(s['groupId'])}: participants affected, of {s.get('numAtRisk')} at risk", s.get("numAffected")))
    return out


def by_id(fields: list[dict]) -> dict[str, dict]:
    return {f["id"]: f for f in fields}
