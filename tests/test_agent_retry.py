"""Tests for strict JSON retry behavior."""
import json

from core.agent.agent import RecapAgent
from core.agent.critic import critique_frames
from core.agent.session import AgentSession
from core.editor.model import Timeline, TimelineClip
from core.project import Project


class RetryProvider:
    def __init__(self):
        self.calls = 0

    def generate_text(self, prompt, system_prompt=None):
        self.calls += 1
        if self.calls == 1:
            return "I will edit this for you."
        return json.dumps({
            "summary": "caption", "message": "ok",
            "steps": [{"tool": "add_caption",
                       "args": {"text": "Hook", "start": 0,
                                "duration": 1}}],
        })

    def generate_with_images(self, prompt, image_paths, system_prompt=None):
        return "not json"


class CriticRetry(RetryProvider):
    def generate_text(self, prompt, system_prompt=None):
        return json.dumps({
            "scores": {"emotion": 8, "story": 8, "rhythm": 8,
                       "eye_trace": 8, "screen_direction": 8, "spatial": 8},
            "verdict": "pass", "issues": [], "suggestions": [],
        })


def test_planner_retries_once_on_invalid_json(tmp_path):
    provider = RetryProvider()
    timeline = Timeline()
    timeline.add(TimelineClip("samples/test.mp4", 0, 6))
    result = RecapAgent(provider, AgentSession(
        None, root=str(tmp_path / "agent"))).run(
            "add a caption", Project(name="retry"), timeline)
    assert result.changes
    assert provider.calls == 2


def test_critic_retries_once_on_invalid_json():
    result = critique_frames(
        CriticRetry(), ["frame.jpg"], {"duration": 1})
    assert result.verdict == "pass"
    assert result.weighted > 0
