"""The agent receives the researched professional craft brief."""
from core.agent.skills import EDITING_SKILLS, skill_brief


def test_professional_skills_are_present():
    brief = skill_brief()
    for token in ("J-cuts", "match cuts", "cutaways", "MONTAGE",
                  "SOUND DESIGN", "duck music", "COLOR", "MOTION",
                  "MULTICAM", "ACCESSIBILITY", "DELIVERY"):
        assert token.lower() in brief.lower(), token


def test_skill_brief_is_prompt_ready():
    assert len(EDITING_SKILLS) >= 18
    assert all(line.strip() for line in EDITING_SKILLS)
