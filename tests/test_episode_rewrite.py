"""Tests for the whole-episode narration rewrite."""
from core.ai.episode_rewrite import rewrite_episode
from core.project import Project, Segment, Visual


class FakeProvider:
    def generate_text(self, prompt, system_prompt=None):
        return ('{"segments":['
                '{"id":1,"narration":"The gate opens slowly as Ji-u steps into the ruined city."},'
                '{"id":2,"narration":"He walks through the dark arch and never looks back."}]}')


def test_rewrite_covers_chunk_by_order():
    project = Project(name="rewrite", source_type="comic", source_files=[])
    project.add_segment(Segment(
        id=1, visual=Visual(type="image", file="a.jpg", start=0, end=5),
        narration="old one", word_budget=15,
        analysis="A gate opens."))
    project.add_segment(Segment(
        id=2, visual=Visual(type="image", file="b.jpg", start=5, end=10),
        narration="old two", word_budget=15,
        analysis="He walks through."))
    changed = rewrite_episode(project, FakeProvider())
    assert changed == 2
    assert project.segments[0].narration.startswith("The gate opens")
    assert project.segments[1].narration.startswith("He walks through")
