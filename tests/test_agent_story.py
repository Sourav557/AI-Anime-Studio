"""Story graph from narration and visual evidence."""
from core.agent.story_graph import build_story_graph, top_beats
from core.agent.visual_direction import visual_context
from core.editor.model import Timeline
from core.project import load_project


def test_story_graph_has_beats_sections_and_protection():
    project = load_project("acceptance/pilot_3min.json")
    timeline = Timeline.from_project(project)
    graph = build_story_graph(project, timeline, visual_context(timeline))
    assert graph["beats"]
    assert graph["sections"]["setup"]
    assert graph["sections"]["climax"]
    assert isinstance(graph["protected_ids"], list)
    top = top_beats(graph, 3)
    assert top
    assert all(beat.get("narration") for beat in top)
