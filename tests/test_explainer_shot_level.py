"""v8 shot-level narration + training eval regression tests."""
from core.explainer.eval import run_eval
from core.explainer.shot_script import (chain_clauses,
                                        clause_for_event,
                                        coverage_report,
                                        select_spine)


def _event(shot, start, labels, action="unknown", setting="sky",
           conf=0.8, imp=0.5, actors=None, objects=None):
    return {"id": f"ev_{shot}", "shot_id": shot, "start": start,
            "end": start + 2.6, "shot_start": start,
            "shot_end": start + 4.0, "actors": actors or [],
            "action": action, "objects": objects or [],
            "setting": setting, "people": "1", "dialogue": "",
            "subtitle": "", "confidence": conf, "clip_pass": True,
            "clip_labels": labels, "clip": {"score": 0.25},
            "importance": imp, "motion": 0.5, "brightness": 0.5,
            "crop_center_x": 0.5, "crop_center_x_end": None,
            "verified": True}


def test_clause_describes_only_its_shot():
    device = _event("s1", 60, ["glowing circular device"],
                    setting="city", objects=["device"])
    clause = clause_for_event(device)
    assert "device" in clause.lower()
    assert "city" not in clause.lower()
    assert 6 <= len(clause.split()) <= 10


def test_no_line_spans_mismatched_shot():
    rain = _event("s1", 90, ["rain"], setting="night")
    woman = _event("s2", 126, ["old woman"], action="standing",
                   setting="night", actors=["old woman"])
    clauses = chain_clauses([rain, woman])
    assert "rain" in clauses[0].lower()
    assert "rain" not in clauses[1].lower()
    assert "old woman" in clauses[1].lower()


def test_connector_only_for_linked_neighbours():
    a = _event("s1", 10, ["red-haired man"], actors=["man"])
    b = _event("s2", 20, ["face close-up"], actors=["man"])
    c = _event("s3", 30, ["airplane"], actors=[])
    clauses = chain_clauses([a, b, c])
    assert clauses[1].split(",")[0] in (
        "Then", "But then", "Meanwhile", "After that")
    assert not clauses[2].startswith(
        ("Then,", "But then,", "Meanwhile,", "After that,"))


def test_coverage_gates():
    events = [_event(f"s{i}", t, ["open landscape"])
              for i, t in enumerate((5, 60, 110, 135))]
    report = coverage_report(events, 147.0)
    assert report["ok"], report
    late = [_event("s1", 60, ["rain"]), _event("s2", 80, ["rain"])]
    report = coverage_report(late, 147.0)
    assert not report["ok"] and len(report["warnings"]) >= 2


def test_spine_covers_story_and_returns_spares():
    events = []
    for i in range(30):
        events.append(_event(f"s{i:02d}", i * 4.8,
                             ["open landscape"] if i % 3
                             else ["red-haired man"],
                             imp=0.9 if i == 27 else 0.4))
    selected, spares = select_spine(events, 55.0, 147.0)
    assert 10 <= len(selected) <= 24
    assert selected == sorted(selected, key=lambda e: e["start"])
    assert selected[0]["start"] / 147.0 < 0.15
    assert selected[-1]["start"] / 147.0 > 0.85
    assert spares
    assert not ({e["id"] for e in selected}
                & {e["id"] for e in spares})


def test_training_eval_all_flaw_cases_pass():
    result = run_eval()
    failed = [r for r in result["results"] if not r["passed"]]
    assert result["ok"], failed
    assert result["total"] >= 17
