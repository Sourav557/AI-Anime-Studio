"""Professional recap narration: names, arc, quality checker."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.ai.characters import (
    apply_character_bible, arc_role, drop_nonstory_segments,
    extract_names_from_text, fix_generic_character, is_nonstory_segment,
    match_character, parse_character_bible)
from core.ai.script import check_narration_quality, trim_to_complete
from core.project import Project, Segment, Visual

BIBLE = ("Bam: brown-haired boy protagonist; Rachel: blonde girl; "
         "Rak: giant crocodile-like warrior; Khun: blue-haired boy")


def test_parse_character_bible():
    entries = parse_character_bible(BIBLE)
    assert [e.name for e in entries] == ["Bam", "Rachel", "Rak", "Khun"]
    assert "blonde" in entries[1].descriptor


def test_match_by_descriptor_and_name():
    entries = parse_character_bible(BIBLE)
    assert match_character(
        "a girl with blonde hair smiles at gold coins", entries).name \
        == "Rachel"
    assert match_character(
        "close-up of fangs, a crocodile-like head in red",
        entries).name == "Rak"
    assert match_character("Khun watches silently", entries).name == "Khun"
    assert match_character("an empty sky", entries) is None


def test_extract_names_from_dialogue():
    entries = parse_character_bible(BIBLE)
    assert extract_names_from_text(
        "Rachel, wait! Bam shouted.", entries) == ["Bam", "Rachel"] or \
        set(extract_names_from_text(
            "Rachel, wait! Bam shouted.", entries)) == {"Bam", "Rachel"}


def test_fix_generic_character_uses_name():
    entries = parse_character_bible(BIBLE)
    seg = Segment(id=1, analysis="character with blonde hair and wide eyes")
    fixed = fix_generic_character(
        "A character smiles at the gold.", seg, entries)
    assert fixed.startswith("Rachel")
    assert "character" not in fixed.lower()


def test_fix_generic_character_descriptor_fallback():
    seg = Segment(id=1, analysis="a character with green skin and purple hair")
    fixed = fix_generic_character(
        "The character grips a sword.", seg, [])
    assert "the character" not in fixed.lower()
    assert "green skin" in fixed


def test_apply_bible_to_project():
    proj = Project(name="comic_recap")
    apply_character_bible(proj, series="Tower of God", spec=BIBLE)
    assert proj.settings["series"] == "Tower of God"
    assert proj.cast == ["Bam", "Rachel", "Rak", "Khun"]
    assert proj.settings["story_bible"]["characters"][0]["name"] == "Bam"


def test_arc_roles():
    assert arc_role(0, 7) == "hook"
    assert arc_role(6, 7) == "cliffhanger"
    assert arc_role(3, 7) in ("setup", "escalation")


def test_nonstory_segments_dropped():
    proj = Project()
    proj.segments = [
        Segment(id=1, analysis="Rachel smiles at gold coins"),
        Segment(id=2, analysis="black background, title card credit page"),
        Segment(id=3, analysis="cover art, volume 1 now available preorder"),
        Segment(id=4, analysis="Bam grips a sword"),
    ]
    assert is_nonstory_segment(proj.segments[1])
    assert drop_nonstory_segments(proj) == 2
    assert [s.id for s in proj.segments] == [1, 4]


def test_trim_never_ends_mid_phrase():
    text = ("Rachel's eyes go wide as a golden light opens, unveiling "
            "something she has wanted her whole life")
    trimmed = trim_to_complete(text, 12)
    assert not trimmed.rstrip(".").endswith("unveiling")
    assert trimmed.endswith(".")


def test_quality_checker_flags_old_output():
    old = "A character's glowing smile marks a pivotal moment of revelation."
    issues = check_narration_quality(old)
    assert any("generic" in i for i in issues)
    assert any("pivotal" in i for i in issues)


def test_quality_checker_passes_pro_line():
    line = ("What do you desire? For Rachel, the answer is gold, "
            "and the Tower is about to make her pay for it.")
    assert check_narration_quality(line, role="hook") == []


def test_wrong_names_guard():
    from core.ai.characters import wrong_names
    entries = parse_character_bible(BIBLE)
    assert wrong_names("Rachel grips her sword.", entries, []) == ["Rachel"]
    assert wrong_names("Rachel smiles.", entries, ["Rachel"]) == []


def test_like_is_not_a_keyword():
    entries = parse_character_bible(BIBLE)
    rak = [e for e in entries if e.name == "Rak"][0]
    assert "like" not in rak.keywords()
    assert match_character(
        "a character with light blue hair and blue eyes, like a "
        "warrior", entries).name in ("Khun", "Rak")
    assert match_character(
        "a swordsman stands like a statue", entries) is None
