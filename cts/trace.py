"""Plain-rule tracing shared by the guard and the eval checks: numbers, claims and reading level."""

from __future__ import annotations

import itertools
import math
import re

# identifiers that contain digits but are not results: ABT-494, IL-23, COVID-19, NCT01234567, Rinvoq45
_IDENT = re.compile(r"\b[A-Za-z]+[-‐‑]?\d+[A-Za-z0-9-]*\b")
_NUM = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?![\w])")
_CLAIM = re.compile(
    r"\b(significant(?:ly)?|statistically|superior(?:ity)?|prov(?:ed|en)|effective(?:ly|ness)?|efficacious|(?<!test[- ]of[- ])cures?d?)\b",
    re.I,
)


def numbers(text: str) -> list[str]:
    """Number tokens a reader would take as data, as written (commas removed)."""
    clean = _IDENT.sub(" ", text)
    return [m.replace(",", "") for m in _NUM.findall(clean)]


def _decimals(tok: str) -> int:
    return len(tok.split(".")[1]) if "." in tok else 0


def allowed_values(texts: list[str], families: dict[str, list[float]] | None = None) -> list[float]:
    base = sorted({float(n) for t in texts for n in numbers(t)})
    derived = set(base)
    for a, b in itertools.permutations(base, 2):
        derived.add(abs(a - b))
        if b:
            derived.add(a / b * 100)  # a share of b, as a percent
    for vals in (families or {}).values():
        if len(vals) > 1:
            derived.add(sum(vals))  # a total across groups, e.g. completers in every group
    return sorted(derived)


def _round_half_up(y: float, d: int) -> float:
    q = 10 ** d
    return math.floor(abs(y) * q + 0.5) / q


def traced(tok: str, allowed: list[float]) -> bool:
    x, d = float(tok), _decimals(tok)
    for y in allowed:
        if abs(x - y) < 1e-9 or abs(_round_half_up(y, d) - x) < 1e-9 or abs(round(y, d) - x) < 1e-9:
            return True
    return False


_HEDGE = re.compile(r"\b(about|around|roughly|nearly|almost|approximately|close to|over|more than|fewer than|less than|under|just under|just over)\s+$", re.I)
_RATIO = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s+(?:in|out of)\s+(?:every\s+)?(\d+)(?![\w])", re.I)
_CI = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*%\s*(?:CI|confidence)", re.I)


def _families(cited_fields: list[dict]) -> dict[str, list[float]]:
    fam: dict[str, list[float]] = {}
    for f in cited_fields:
        key = re.sub(r"\.(?:[A-Z]{2}\d{3})\.", ".*.", f["id"])
        if key != f["id"]:
            ns = numbers(f["value"])
            if ns:
                fam.setdefault(key, []).append(float(ns[0]))
    return fam


def untraced_numbers(sentence: str, cited_fields: list[dict]) -> list[str]:
    """Numbers in the sentence that no cited field supports.

    A number traces if it is posted in a cited field, a rounding of one, a difference or percentage
    of two, or a total across groups of the same field. Plain-language forms also trace: a hedged number
    ("about 300") within 5% of a traced value, a ratio ("3 in 4", "51 out of 100") within 5.5 points of a
    traced percentage, and the confidence level in "95% CI".
    """
    allowed = allowed_values([f"{f['label']} {f['value']}" for f in cited_fields], _families(cited_fields))
    ok_spans: list[tuple[int, int]] = []
    clean = _IDENT.sub(lambda m: " " * len(m.group(0)), sentence)
    for m in _CI.finditer(clean):
        if float(m.group(1)) in (80, 90, 95, 97.5, 99):
            ok_spans.append(m.span(1))
    for m in _RATIO.finditer(clean):
        n, den = float(m.group(1)), float(m.group(2))
        if den in (2, 3, 4, 5, 10, 20, 100, 1000) and n <= den:
            pct, tol = n / den * 100, min(100 / (2 * den), 5) + 0.5
            if any(abs(pct - y) <= tol for y in allowed):
                ok_spans += [m.span(1), m.span(2)]
    bad = []
    for m in _NUM.finditer(clean):
        tok = m.group(1).replace(",", "")
        if any(a <= m.start() < b for a, b in ok_spans) or traced(tok, allowed):
            continue
        if _HEDGE.search(clean[: m.start()]):
            x = float(tok)
            if any(abs(x - y) <= max(0.05 * y, 0.5) for y in allowed):
                continue
        bad.append(tok)
    return bad


def _p(value: str) -> float | None:
    m = re.search(r"(\d*\.\d+|\d+)", value or "")
    return float(m.group(1)) if m else None


def significant_p_cited(cited_ids: list[str], fields_by_id: dict[str, dict]) -> bool:
    for fid in cited_ids:
        if re.fullmatch(r"P\d+\.A\d+\.p", fid):
            p = _p(fields_by_id.get(fid, {}).get("value", ""))
            if p is not None and p < 0.05:
                return True
    return False


def claim_words(sentence: str, cited_fields: list[dict] | None = None) -> list[str]:
    """Claim words in the sentence, except ones that name a cited outcome (for example "clinical cure rate")."""
    source = " ".join(f"{f['label']} {f['value']}" for f in (cited_fields or [])).lower()
    return [m.group(0) for m in _CLAIM.finditer(sentence) if m.group(0).lower() not in source]


def _syllables(word: str) -> int:
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 0
    groups = re.findall(r"[aeiouy]+", w)
    n = len(groups)
    if w.endswith("e") and n > 1 and not w.endswith("le"):
        n -= 1
    return max(n, 1)


def fk_grade(text: str) -> float:
    sentences = max(1, len(re.findall(r"[.!?]+(?:\s|$)", text)))
    words = re.findall(r"[A-Za-z][A-Za-z'-]*", text)
    if not words:
        return 0.0
    syl = sum(_syllables(w) for w in words)
    return round(0.39 * len(words) / sentences + 11.8 * syl / len(words) - 15.59, 1)
