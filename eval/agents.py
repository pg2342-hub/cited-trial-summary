"""The setups the gate compares, each called with one case input {"nct", "fields"}.

template         fill-in-the-blank text from the posted fields (cts.template)
claude_plain     Claude drafts both documents with citations; nothing checks them (live: calls the API)
claude_guarded   the prototype: Claude's draft, then cts.guard pulls any sentence that fails
recorded_*       the same two, replayed from recordings/claude.jsonl with no model calls, so CI is free
"""

from __future__ import annotations

from pathlib import Path

from golive_gate import Response
from golive_gate.agents import Cassette

from cts import guard, template
from cts.drafter import draft

REC = Path(__file__).resolve().parent.parent / "recordings" / "claude.jsonl"


def template_agent(ci):
    return template.draft(ci["nct"], ci["fields"])


def claude_plain(ci):
    d = draft(ci["nct"], ci["fields"])
    return Response(d.draft, d.cost_usd)


_tapes: dict[str, Cassette] = {}


def _tape(name):
    if name not in _tapes:
        _tapes[name] = Cassette(REC)
    return _tapes[name]


def recorded_plain(ci):
    return _tape("plain").replay(ci)


def recorded_guarded(ci):
    r = _tape("guarded").replay(ci)
    return Response(guard.check(r.output, ci["fields"]), r.cost_usd, r.latency_s)
