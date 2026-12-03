from cts.guard import check
from cts.trace import fk_grade, numbers, untraced_numbers

F = [
    {"id": "STUDY.enrollment", "label": "Participants enrolled (actual)", "value": "648"},
    {"id": "P1.OG000.value", "label": "Primary outcome 1, Drug 15 mg (percentage of participants)", "value": "71.2"},
    {"id": "P1.OG001.value", "label": "Primary outcome 1, Placebo (percentage of participants)", "value": "36.1"},
    {"id": "P1.A1.p", "label": "Primary outcome 1, Drug 15 mg vs Placebo: p-value (CMH)", "value": "<0.001"},
    {"id": "P2.A1.p", "label": "Primary outcome 2, Drug vs Placebo: p-value", "value": "0.41"},
    {"id": "AE.EG000.serious", "label": "Drug: participants with a serious adverse event, of 324 at risk", "value": "13"},
    {"id": "P1.timeframe", "label": "Primary outcome 1: time frame", "value": "Week 12"},
]


def test_numbers_skip_identifiers():
    assert numbers("ABT-494 and IL-23 in NCT01234567 at Week 12, 1,234 people") == ["12", "1234"]


def test_rounding_difference_and_percent_trace():
    cited = [F[1], F[2]]
    assert untraced_numbers("71% versus 36%, a difference of 35.1 points", cited) == []
    assert untraced_numbers("13 of 324 (4%) had a serious event", [F[5]]) == []
    assert untraced_numbers("72% responded", cited) == ["72"]


def test_guard_blocks_uncited_untraced_and_overclaim():
    d = {
        "synopsis": [
            {"text": "The trial enrolled 648 people.", "cites": ["STUDY.enrollment"]},
            {"text": "The trial enrolled 650 people.", "cites": ["STUDY.enrollment"]},
            {"text": "Response was significantly higher at Week 12.", "cites": ["P1.OG000.value", "P1.timeframe"]},
            {"text": "Response was significantly higher (p<0.001).", "cites": ["P1.OG000.value", "P1.A1.p"]},
            {"text": "Drug was effective on outcome 2.", "cites": ["P2.A1.p"]},
            {"text": "No source here.", "cites": []},
        ],
        "lay_summary": [],
        "needs_writer": [],
    }
    out = check(d, F)
    kept = [s["text"] for s in out["synopsis"]]
    assert kept == ["The trial enrolled 648 people.", "Response was significantly higher (p<0.001)."]
    assert len(out["blocked"]) == 4


def test_fk_grade_orders_plain_and_dense():
    plain = "The medicine helped more people than the dummy pill. Most side effects were mild."
    dense = "Upadacitinib demonstrated statistically significant improvements in radiographic progression versus methotrexate monotherapy."
    assert fk_grade(plain) < fk_grade(dense)


def test_plain_language_forms_trace():
    enr = [{"id": "STUDY.enrollment", "label": "Participants enrolled (actual)", "value": "304"}]
    assert untraced_numbers("About 300 people took part.", enr) == []
    assert untraced_numbers("Exactly 300 people took part.", enr) == ["300"]
    assert untraced_numbers("About 250 people took part.", enr) == ["250"]
    pct = [{"id": "P1.OG000.value", "label": "Primary outcome 1, Drug (percent)", "value": "72.4"}]
    assert untraced_numbers("About 3 in 4 people improved.", pct) == []
    assert "2" in untraced_numbers("About 1 in 2 people improved.", pct)
    assert untraced_numbers("Rates were 72.4% (95% CI 60 to 80).", pct + [{"id": "P1.A1.estimate", "label": "e", "value": "60 to 80"}]) == []


def test_totals_across_groups_and_half_up():
    flow = [{"id": "FLOW.FG000.completed", "label": "A: completed", "value": "223"},
            {"id": "FLOW.FG001.completed", "label": "B: completed", "value": "215"},
            {"id": "FLOW.FG002.completed", "label": "C: completed", "value": "10"}]
    assert untraced_numbers("In all, 448 completed.", flow) == []
    assert untraced_numbers("In all, 449 completed.", flow) == ["449"]
    half = [{"id": "P1.OG000.value", "label": "x", "value": "62.50"}]
    assert untraced_numbers("About 63 in every 100 reached the goal.", half) == []


def test_count_words_count_as_present():
    import importlib, sys
    sys.path.insert(0, "eval")
    checks = importlib.import_module("checks")
    assert checks._appears("1", "One death occurred in the 15 mg group.")
    assert not checks._appears("2", "One death occurred.")
