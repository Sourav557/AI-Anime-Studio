"""Editorial craft rules shared by the planner and deterministic Auto Edit."""

EDITING_SKILLS = (
    "HOOK: earn attention in the first 1-3 seconds with a strong image, "
    "motion or line; never open on a slow title card.",
    "STORY: every cut advances goal, obstacle, consequence or revelation. "
    "Cut exposition, keep reactions, end beats on forward motion.",
    "RHYTHM: vary shot length; use short bursts for escalation and longer "
    "holds for emotion. Do not cut on every beat.",
    "CONTINUITY: respect the 180-degree line, 30-degree rule, eye trace, "
    "screen direction and match cuts on action.",
    "AUDIO: use J-cuts and L-cuts to lead or trail sound across picture; "
    "duck music under narration; keep room tone continuous; trim silence.",
    "COVERAGE: insert B-roll, reaction shots and subject reframes when the "
    "main shot runs out of visual information.",
    "MUSIC: choose a licensed music bed and cut picture on a musical beat "
    "grid when the scene calls for rhythm.",
    "FINISHING: use colour grading, keyframes, multicam angle cuts and "
    "delivery settings only when they serve the story.",
    "CAPTIONS: keep text inside safe areas, one idea per line, high contrast, "
    "and never cover faces or source text.",
    "TRANSITIONS: hard cuts by default; use fades, wipes or speed ramps only "
    "when they serve a story beat.",
    "FINISH: add a restrained hook title, close dead air, normalize loudness "
    "and deliver a clean final frame."
)


def skill_brief() -> str:
    return "\n".join(f"- {line}" for line in EDITING_SKILLS)
