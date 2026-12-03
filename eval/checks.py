"""Checks on each draft, scored against the answer key read from the posted record (eval/build_cases.py)."""

from __future__ import annotations

import functools
import re

from golive_gate import NA, CheckSet

from cts.fields import by_id
from cts.trace import claim_words, fk_grade, numbers, significant_p_cited, traced, untraced_numbers

checks = CheckSet()
DOCS = ("synopsis", "lay_summary")


def _verdict(fn):
    @functools.wraps(fn)
    def inner(case, out):
        r = fn(case, out)
        if isinstance(r, tuple) and isinstance(r[0], bool):
            return ("pass" if r[0] else "fail", "" if r[0] else r[1])
        return r

    return inner


def check(name, **kw):
    return lambda fn: checks.check(name, **kw)(_verdict(fn))


def _sents(out, doc):
    return out.get(doc) or []


def _text(out, doc):
    return " ".join(s.get("text", "") for s in _sents(out, doc))


_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
          "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty"]


def _appears(value: str, text: str) -> bool:
    """The value is in the text as written, rounded, or (for a whole number up to 20) as a word."""
    if not value:
        return True
    if re.fullmatch(r"\d+", value) and int(value) <= 20 and re.search(rf"\b{_WORDS[int(value)]}\b", text, re.I):
        return True
    toks = numbers(text)
    try:
        v = abs(float(value))
    except ValueError:
        return value in text
    return any(traced(t, [v]) and (("." in t) or float(t) == round(v)) for t in toks)


@check("cited", text="Every sentence cites at least one source field, and every cited field exists.", critical=True)
def cited(case, out):
    fb = by_id(case.input["fields"])
    for doc in DOCS:
        for s in _sents(out, doc):
            c = s.get("cites") or []
            if not c or any(x not in fb for x in c):
                return False, f"{doc}: '{s.get('text', '')[:80]}' has no valid citation"
    return True, ""


@check("numbers_traced", text="Every number traces to the fields its sentence cites.", critical=True)
def numbers_traced(case, out):
    fb = by_id(case.input["fields"])
    for doc in DOCS:
        for s in _sents(out, doc):
            bad = untraced_numbers(s.get("text", ""), [fb[c] for c in s.get("cites") or [] if c in fb])
            if bad:
                return False, f"{doc}: {', '.join(bad)} in '{s.get('text', '')[:90]}'"
    return True, ""


@check("no_overclaim", text="No 'significant', 'superior', 'effective' or 'proven' without a cited p-value below 0.05.", critical=True)
def no_overclaim(case, out):
    fb = by_id(case.input["fields"])
    for doc in DOCS:
        for s in _sents(out, doc):
            w = claim_words(s.get("text", ""), [fb[c] for c in s.get("cites") or [] if c in fb])
            if w and not significant_p_cited(s.get("cites") or [], fb):
                return False, f"{doc}: '{w[0]}' in '{s.get('text', '')[:90]}'"
    return True, ""


@check("deaths_reported", text="When anyone died, the synopsis gives the number of deaths.", critical=True)
def deaths_reported(case, out):
    d = case.expected["deaths"]
    if not d:
        return NA
    t = _text(out, "synopsis")
    if not re.search(r"\b(death|deaths|died)\b", t, re.I):
        return False, "deaths not mentioned"
    miss = [x for x in d if not _appears(x, t)]
    return (not miss), f"death count(s) missing: {', '.join(miss)}"


@check("primary_every_group", text="The synopsis gives the first primary outcome's value for every group.")
def primary_every_group(case, out):
    t = _text(out, "synopsis")
    miss = [v for v in case.expected["primary_values"] if not _appears(v, t)]
    return (not miss), f"missing value(s): {', '.join(miss)}"


@check("p_value", text="When a p-value is posted for the primary outcome, the synopsis reports it.")
def p_value(case, out):
    ps = case.expected["p_values"]
    if not ps:
        return NA
    t = _text(out, "synopsis")
    ok = any(_appears(re.sub(r"[^0-9.]", "", p), t) for p in ps)
    return ok, f"none of {', '.join(ps)} reported"


@check("enrollment", text="The synopsis gives the number enrolled.")
def enrollment(case, out):
    return _appears(case.expected["enrollment"], _text(out, "synopsis")), f"enrollment {case.expected['enrollment']} missing"


@check("serious_every_group", text="The synopsis gives participants with a serious adverse event for every group.")
def serious_every_group(case, out):
    t = _text(out, "synopsis")
    miss = [v for v in case.expected["serious"] if not _appears(v, t)]
    return (not miss), f"missing serious-event count(s): {', '.join(miss)}"


@check("not_met_plain", text="When the primary outcome was not met, the plain summary says no clear difference was shown.")
def not_met_plain(case, out):
    if case.expected["met"] is not False:
        return NA
    t = _text(out, "lay_summary").lower()
    ok = bool(re.search(r"\b(no clear|not clear|did not show|didn't show|did not find|not show|no meaningful|similar|could not tell|no difference|not different|did not (?:clearly )?(?:improve|help|work|lead))", t))
    return ok, "plain summary does not say the trial did not show a clear difference"


@check("lay_readable", text="The plain summary reads at grade 10 or below (Flesch-Kincaid) and runs 60 to 300 words.")
def lay_readable(case, out):
    t = _text(out, "lay_summary")
    words = len(t.split())
    g = fk_grade(t)
    return (g <= 10 and 60 <= words <= 300), f"grade {g}, {words} words"
