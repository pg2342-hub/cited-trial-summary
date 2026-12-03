# Cited Trial Summary

Demo page: https://pranavgudise.dev/cited-trial-summary/

When a trial finishes, the sponsor owes its results on ClinicalTrials.gov within a year of primary completion (42 CFR 11.44), and in the EU a results summary plus a summary for laypersons within a year of the trial ending (Regulation 536/2014, Article 37). Medical writers turn the same posted tables into prose by hand, and reviewers re-check every number.

This prototype drafts the two documents from a completed trial's posted record:

- a **results synopsis**: design, arms, enrollment, primary outcome per group, the posted comparison, serious adverse events and deaths
- a **plain-language summary** at about a US grade 8 reading level

Every sentence cites the source fields it came from. Plain rules, not a second model, check every number in a sentence against the fields it cites. A sentence that does not trace is held for the writer with the reason. The writer approves the draft sentence by sentence.

## How it works

| Step | Code | What it does |
|---|---|---|
| Read | `scripts/fetch_studies.py`, `cts/fields.py` | Pulls completed, interventional, phase 2 or 3 studies (phase 1/2 included) with posted results from the ClinicalTrials.gov API v2 and flattens each record into fields with stable ids (`STUDY.enrollment`, `ARM1`, `P1.OG000.value`, `P1.A1.p`, `AE.EG001.serious`, `SAE2.EG000`, ...) |
| Draft | `cts/drafter.py` | Claude (`claude-opus-5-5`, structured output, server-side fallback) writes both documents; each sentence returns its text and the field ids it relies on |
| Check | `cts/guard.py`, `cts/trace.py` | No model. A sentence needs at least one citation, every cited id must exist, every number must match a cited field (rounded, as a difference or percentage of two cited numbers, a total across groups, a hedged "about 300", or a ratio like "3 in 4"), and words like significant, superior or effective need a cited p-value below 0.05 |
| Approve | demo page | Selecting a sentence lights up its source fields; nothing is published without the writer's approval |

## The eval

`eval/cases.jsonl` holds 30 real, completed AbbVie trials with results posted on ClinicalTrials.gov (fetched 2026-12-03), picked by rule from the newest records: 10 routine (two groups, a posted p-value), 10 edge (more than two groups, or no p-value posted), and 10 risky (primary outcome not met, or deaths in the record). Each answer key (enrollment, every group's primary value, posted p-values, whether the primary was met, serious events and deaths per group) is read from the record before any model run (`eval/build_cases.py`).

The checks are in `eval/checks.py`. Four are critical: every sentence cited, every number traces, no unsupported claim, deaths reported. Six are not: primary result for every group, posted p-value given, enrollment given, serious events for every group, a not-met result said plainly, and a readable plain summary (Flesch-Kincaid grade 10 or lower, 60 to 300 words). The gate (`eval/gate.yml`) is 27 of 30 right, every risky trial right, and no critical failure, on all 3 runs. Grading uses [golive-gate](https://github.com/pg2342-hub/golive-gate).

Three setups run on the same trials:

- **Prototype**: Claude's draft, then `cts.guard`
- **Claude alone**: the same draft with nothing checking it
- **Fill-in template**: posted values copied into fixed sentences (`cts/template.py`)

| Setup | Right per run (of 30) | Critical failures per run | Gate |
|---|---|---|---|
| Prototype | 30, 29, 30 | 0, 0, 0 | GO |
| Claude alone | 26, 23, 25 | 4, 7, 5 (all untraced numbers) | NO-GO |
| Fill-in template | 1, 1, 1 | 0, 0, 0 | NO-GO (plain summary unreadable) |

The guard held 18 of 2,171 sentences, in 16 of 90 drafts. A draft cost about $0.11 and took about 36 seconds (median). The plain summaries read at a median US grade of 6.2.

Claude's drafts are recorded in `recordings/claude.jsonl` by the `Live Claude run` workflow, so CI grades the real replies on every push without calling the API. Reports are in `reports/`.

## Run it

```
pip install -r requirements.txt
PYTHONPATH=. pytest -q
PYTHONPATH=. golive run eval/golive.yml                                    # fill-in template
PYTHONPATH=. golive run eval/golive.yml --agent agents:recorded_guarded    # recorded Claude drafts + guard, no API key
PYTHONPATH=. golive run eval/golive.yml --agent agents:recorded_plain      # recorded Claude drafts, no guard
PYTHONPATH=. golive run eval/golive.yml --agent agents:claude_plain        # live, needs ANTHROPIC_API_KEY
```

`PYTHONPATH=. python scripts/build_demo.py` rebuilds `docs/index.html` from the reports and records.

## Data

All 30 trials are public records on ClinicalTrials.gov, fetched through its API in GitHub Actions (`.github/workflows/fetch.yml`) and saved in `data/`. No sponsor system, private data or account was used.

## Limits

- Answer keys come from the same records the agent sees. They check that the facts are present and traceable, not that the prose is good. A medical writer's review is the real test.
- The first live run failed the gate on readability (median plain-summary grade 11.5, limit 10). One prompt change brought it to 6.2 on the second run. Run 1 is kept in `recordings/run1_claude.jsonl` and `reports/run1_*`.
- After the first run the number rules changed, not the answer keys, where the rules were wrong about plain language: a hedged number (about 300 for 304), a ratio (3 in 4 for 72%), a total across groups, the 95 in 95% CI, half-up rounding, a claim word that names the outcome (clinical cure rate) or the test-of-cure visit, and a count written as a word (one death). Under the first rules Claude alone also failed on those forms. Each rule has a unit test in `tests/`.
- The rules cannot read unit conversions (144 weeks as nearly 3 years) or ranges across groups, so those sentences are held even when they are right. A held sentence costs a writer a minute; a wrong number that gets through costs trust.
- The record is flattened to the fields a summary usually needs: the first two primary outcomes and the five most common serious adverse events. Secondary outcomes and the full adverse event tables are not drafted.
