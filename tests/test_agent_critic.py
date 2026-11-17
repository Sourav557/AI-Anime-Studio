"""Tests for the frame-grounded visual critic and agent critic loop."""
import json

from core.agent.agent import RecapAgent
from core.agent.critic import critique_frames, parse_critic
from core.agent.session import AgentSession
from core.editor.model import Timeline, TimelineClip
from core.project import Project


class FakeVision:
    def __init__(self, payload):
        self.payload = payload

    def generate_text(self, prompt, system_prompt=None):
        return json.dumps({
            "summary": "caption", "message": "ok",
            "steps": [{"tool": "add_caption",
                       "args": {"text": "Hook", "start": 0,
                                "duration": 1}}],
        })

    def generate_with_images(self, prompt, image_paths, system_prompt=None):
        assert image_paths
        return self.payload


class FakeBundle:
    frames = ["frame.jpg"]
    cleaned = False

    def cleanup(self):
        self.cleaned = True


def _timeline():
    timeline = Timeline()
    timeline.add(TimelineClip("samples/test.mp4", 0, 6))
    return timeline


def test_parse_critic_weighted_score():
    result = parse_critic(json.dumps({
        "scores": {"emotion": 10, "story": 10, "rhythm": 10,
                   "eye_trace": 10, "screen_direction": 10,
                   "spatial": 10},
        "verdict": "pass", "issues": [], "suggestions": [],
    }))
    assert result.verdict == "pass"
    assert result.weighted == 10.0


def test_critique_frames_requires_images():
    try:
        critique_frames(FakeVision("{}"), [], {})
    except ValueError as exc:
        assert "No frames" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_agent_attaches_visual_critic(tmp_path):
    vision = FakeVision(json.dumps({
        "scores": {"emotion": 8, "story": 7, "rhythm": 6,
                   "eye_trace": 7, "screen_direction": 8, "spatial": 8},
        "verdict": "pass",
        "issues": [],
        "suggestions": ["Hold the reaction shot a little longer."],
    }))
    bundle = FakeBundle()
    agent = RecapAgent(vision, AgentSession(
        None, root=str(tmp_path / "agent")))
    result = agent.run(
        "trim", Project(name="critic"), _timeline(),
        autopilot=True, vision_provider=vision, enable_vision=True,
        proxy_renderer=lambda _timeline: bundle)
    assert result.critic["verdict"] == "pass"
    assert result.critic["weighted"] > 0
    assert bundle.cleaned
    assert (tmp_path / "agent" / "critic.json").exists()
