"""Plain-rule tracing shared by the guard and the eval checks: numbers, claims and reading level."""

from __future__ import annotations

import itertools
import re

# identifiers that contain digits but are not results: ABT-494, IL-23, COVID-19, NCT01234567, Rinvoq45
_IDENT = re.compile(r"\b[A-Za-z]+[-‐‑]?\d+[A-Za-z0-9-]*\b")
_NUM = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?![\w])")
_CLAIM = re.compile(
    r"\b(significant(?:ly)?|statistically|superior(?:ity)?|prov(?:ed|en)|effective(?:ly|ness)?|efficacious|cures?d?)\b",
    re.I,
)


def numbers(text: str) -> list[str]:
    """Number tokens a reader would take as data, as written (commas removed)."""
    clean = _IDENT.sub(" ", text)
    return [m.replace(",", "") for m in _NUM.findall(clean)]


def _decimals(tok: str) -> int:
    return len(tok.split(".")[1]) if "." in tok else 0


def allowed_values(texts: list[str]) -> list[float]:
    base = sorted({float(n) for t in texts for n in numbers(t)})
    derived = set(base)
    for a, b in itertools.permutations(base, 2):
        derived.add(abs(a - b))
        if b:
            derived.add(a / b * 100)  # a share of b, as a percent
    return sorted(derived)


def traced(tok: str, allowed: list[float]) -> bool:
    x, d = float(tok), _decimals(tok)
    for y in allowed:
        if abs(x - y) < 1e-9 or abs(round(y, d) - x) < 1e-9:
            return True
    return False


def untraced_numbers(sentence: str, cited_fields: list[dict]) -> list[str]:
    allowed = allowed_values([f"{f['label']} {f['value']}" for f in cited_fields])
    return [t for t in numbers(sentence) if not traced(t, allowed)]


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


def claim_words(sentence: str) -> list[str]:
    return [m.group(0) for m in _CLAIM.finditer(sentence)]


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
