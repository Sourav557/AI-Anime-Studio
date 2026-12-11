"""Render our own scene-based Easygoing recap; no LLM summarization."""
import sys, json
from pathlib import Path
sys.path.insert(0, ".")

from core.storycore.memory import StoryMemory
from core.storycore.schema import NarrationLine
from core.storycore.director import plan_visuals, compile_recap
from core.storycore.narration import synthesize_lines, attach_narration
from core.storycore.render import render_recap
from core.project import Project

CACHE = r"E:\Anime AI Studio Data\storycore_cache\cfd06a5e030b09896dafa6e2.storycore.json"
OUT = r"E:\Anime AI Studio 1\outputs\easygoing_own"
TEXTS = [
    "An ordinary office worker dies and wakes up in another world as a two-year-old noble child named Van.",
    "He keeps every memory of his old life, but his new body belongs to the son of Lord Jalpa.",
    "His mother, Meera, is already dead. His personal maid, Teal, is stunned when the toddler speaks to her.",
    "Van quickly learns the rule of this world: magic is everything, and status is decided by magical talent.",
    "His father and brothers, Gain, Jard, and Sesto, are expected to master powerful elemental magic.",
    "Everyone assumes Van will inherit fire magic. Van stays silent because he already knows he is different.",
    "A special servant named Espada teaches Van to read, write, and understand the value of tools and trade.",
    "Van discovers that his own power is production magic: the ability to create objects from raw materials.",
    "His family sees production magic as the lowest, most embarrassing form of magic.",
    "Van does not accept that judgment. He trains in secret and keeps building small creations.",
    "The skills from his old life become his advantage: planning, economics, and practical problem solving.",
    "In the city market, Van sees a desperate father trying to sell his own son into slavery.",
    "Van steps in, uses his magic and his authority, and frees the boy.",
    "The boy's name is Rosali. He has no home, so Van takes responsibility for him.",
    "Their slave contract is not cruelty; it is Van's way of giving Rosali legal protection and a place to belong.",
    "Van hides from the deputy commander, spends time with Teal and Espada, and begins building his own household.",
    "When Van's magical aptitude is officially tested, the result is production magic.",
    "His family is disappointed. Van answers them by declaring that production magic is the most important magic of all.",
    "Lord Jalpa then gives Van a frontier village to govern: a remote place used for military training and surrounded by magical beasts.",
    "The village sits near Ferdinand County, on the border of the enemy Lennita Kingdom.",
    "Van understands the truth: this is not a reward. It is an exile designed to remove him from the succession.",
    "He accepts anyway. He will prove that production magic can build something worth ruling.",
    "Gain, the brother who once mocked him, apologizes and asks to come along.",
    "Espada also chooses to leave retirement and follow Van, recognizing the boy's potential.",
    "Van says goodbye to his mother's grave and leaves the only home he has known.",
    "His party sets out with Rosali, Teal, Gain, and Espada.",
    "Van does not see a punishment. He sees an empty territory that he can develop his own way.",
    "With production magic, he can build shelter, tools, trade, and defenses where others see only wilderness.",
    "The episode ends at the beginning of that journey, with Van determined to become a lord worth following.",
    "This is not the story of a boy who was chosen. It is the story of a boy who decides to build his own place in the world.",
]


def main():
    data = json.loads(Path(CACHE).read_text(encoding="utf-8"))
    memory = StoryMemory.from_dict(data["memory"])
    lines = [NarrationLine(f"line_{i + 1:03d}", text, 8.0)
             for i, text in enumerate(TEXTS)]
    project = Project(name="easygoing")
    project.settings["tts_rate"] = "-2%"
    narration = synthesize_lines(lines, project, OUT + r"\narration")
    plan = plan_visuals(lines, memory, skip_intro=75, skip_outro=30)
    timeline = compile_recap(plan, memory)
    attach_narration(timeline, plan, narration)

    class Result:
        pass
    result = Result()
    result.timeline = timeline
    report = render_recap(result, OUT + r"\easygoing_own_full.mp4")
    print(json.dumps({
        "lines": len(lines),
        "unique_shots": len({c.shot_id for c in plan.choices}),
        "duration": report["duration"],
        "qc": report["qc"],
    }, indent=2))


if __name__ == "__main__":
    main()
