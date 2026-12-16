"""Project data model, schema validation, and atomic storage."""
import dataclasses
import json
import logging
import os
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

@dataclasses.dataclass
class Visual:
    type: str = "clip"  # clip | image
    file: Optional[str] = None
    start: float = 0.0
    end: float = 0.0
    crop: Optional[List[int]] = None

@dataclasses.dataclass
class Dialogue:
    start: float = 0.0
    end: float = 0.0
    text: str = ""

@dataclasses.dataclass
class Audio:
    file: Optional[str] = None
    duration: Optional[float] = None

@dataclasses.dataclass
class Segment:
    id: int
    visual: Visual = dataclasses.field(default_factory=Visual)
    dialogue: List[Dialogue] = dataclasses.field(default_factory=list)
    analysis: str = ""
    narration: str = ""
    word_budget: int = 18
    voice_outdated: bool = False
    audio: Audio = dataclasses.field(default_factory=Audio)
    characters: List[str] = dataclasses.field(default_factory=list)
    hook_score: Optional[float] = None
    user_edited: bool = False
    source_label: str = ""
    source_path: str = ""
    analysis_data: Dict[str, Any] = dataclasses.field(default_factory=dict)
    analysis_confidence: Optional[float] = None
    panel_confidence: Optional[float] = None
    panel_bbox: Optional[List[int]] = None
    ocr_text: str = ""

@dataclasses.dataclass
class Project:
    schema_version: int = 1
    name: str = "unnamed"
    source_type: str = "anime"  # anime | comic
    source_files: List[str] = dataclasses.field(default_factory=list)
    settings: Dict[str, Any] = dataclasses.field(default_factory=lambda: {
        "language": "en",
        "voice": "en-US-AvaMultilingualNeural",
        "llm": "ollama"  # free/local default; BYOK cloud optional
    })
    cast: List[Dict[str, Any]] = dataclasses.field(default_factory=list)
    story_so_far: str = ""
    segments: List[Segment] = dataclasses.field(default_factory=list)
    thumbnails: List[str] = dataclasses.field(default_factory=list)
    selected_thumbnail: Optional[str] = None

    def add_segment(self, segment: Segment) -> None:
        self.segments.append(segment)

    def get_segment(self, segment_id: int) -> Optional[Segment]:
        for seg in self.segments:
            if seg.id == segment_id:
                return seg
        return None

    def update_segment(self, segment_id: int, **kwargs: Any) -> bool:
        seg = self.get_segment(segment_id)
        if not seg:
            return False
        for key, value in kwargs.items():
            if hasattr(seg, key):
                setattr(seg, key, value)
        return True

    def mark_user_edited(self, segment_id: int, edited: bool = True) -> bool:
        seg = self.get_segment(segment_id)
        if not seg:
            return False
        seg.user_edited = edited
        return True

    def to_dict(self) -> Dict[str, Any]:
        data = dataclasses.asdict(self)
        # Provider credentials live in the OS credential vault, never on disk.
        for key in ("azure_speech_key", "elevenlabs_key", "openai_key",
                    "omniroute_api_key", "openrouter_key"):
            data.get("settings", {}).pop(key, None)
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        if "schema_version" not in data:
            raise ValueError("Missing schema_version in project data.")
        if data["schema_version"] != 1:
            raise ValueError(f"Unsupported schema version: {data['schema_version']}. Expected 1.")

        segments_data = data.get("segments", [])
        segments = []
        for s_data in segments_data:
            visual_data = s_data.get("visual", {})
            visual = Visual(**visual_data)

            dialogue_data = s_data.get("dialogue", [])
            dialogues = [Dialogue(**d) for d in dialogue_data]

            audio_data = s_data.get("audio", {})
            audio = Audio(**audio_data)

            s_copy = dict(s_data)
            s_copy["visual"] = visual
            s_copy["dialogue"] = dialogues
            s_copy["audio"] = audio
            segments.append(Segment(**s_copy))

        p_data = dict(data)
        p_data["segments"] = segments
        return cls(**p_data)

def save_project(project: Project, filepath: str = "project.json") -> None:
    """Atomically save project to JSON file."""
    dir_name = os.path.dirname(filepath)
    if dir_name and not os.path.exists(dir_name):
        os.makedirs(dir_name, exist_ok=True)

    temp_filepath = filepath + ".tmp"
    try:
        with open(temp_filepath, "w", encoding="utf-8") as f:
            json.dump(project.to_dict(), f, indent=2, ensure_ascii=False)
        if os.path.exists(filepath):
            os.replace(temp_filepath, filepath)
        else:
            os.rename(temp_filepath, filepath)
    except Exception as e:
        if os.path.exists(temp_filepath):
            try:
                os.remove(temp_filepath)
            except OSError:
                pass
        raise RuntimeError(f"Failed to atomically save project to {filepath}: {e}")

def load_project(filepath: str = "project.json") -> Project:
    """Load and validate project from JSON file."""
    if not os.path.exists(filepath):
        raise FileNotFoundError(f"Project file not found: {filepath}")

    try:
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        raise ValueError(f"Corrupted project JSON file {filepath}: {e}")
    except Exception as e:
        raise RuntimeError(f"Failed to read project file {filepath}: {e}")

    return Project.from_dict(data)
