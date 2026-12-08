"""Local visual direction and face-based reaction candidates."""
from core.agent.visual_direction import analyze_image, visual_context
from core.editor.model import Timeline
from core.project import load_project


def test_frame_signal_has_inspectable_metrics():
    signal = analyze_image("docs/screenshots/ui_audit/e2e_audio_5s.jpg")
    assert signal is not None
    assert 0.0 <= signal.brightness <= 1.0
    assert 0.0 <= signal.contrast <= 1.0
    assert signal.visual_interest >= 0.0
    assert signal.faces >= 0


def test_timeline_visual_context_is_local():
    project = load_project("acceptance/pilot_3min.json")
    context = visual_context(Timeline.from_project(project))
    assert context["sampled"] >= 1
    assert context["frames"]
    assert "reaction_candidates" in context
