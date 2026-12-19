"""Library workspace presets: transitions, titles, captions, effects, audio.

Data + apply logic for the Filmora-pattern library workspaces (M1).
Patterns only: every preset here is native to AI Anime Studio, built on
the existing transition registry, caption/title ASS path, clip effects
and bundled CC0 audio. No external assets, stock, or branding.

Colors are stored as design-token names (``color_key``) so this module
stays UI-free; callers resolve them through ``ui.theme.tokens.PAINT``
(or any mapping) when applying. A plain white fallback keeps headless
render/export working without the UI layer.
"""
from __future__ import annotations

import copy
import os
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence

from core.editor.model import Timeline, TimelineClip
from core.render.transitions import TRANSITIONS, normalize_transition

LIBRARY_MIME = "application/x-anime-ai-library"

# Fallback colors when no token mapping is supplied (headless export).
_FALLBACK_COLORS = {
    "paper": "#FFFFFF", "text": "#E7EAF2", "caption_hi": "#FFD166",
    "amber": "#E8B34B", "teal": "#2DD4BF", "rose": "#E06C8A",
    "accent_text": "#9A7BFF", "cyan": "#22D3EE", "ink": "#05070C",
}


def resolve_color(key: str, colors: Optional[Dict[str, str]] = None) -> str:
    if colors and key in colors:
        return str(colors[key])
    return _FALLBACK_COLORS.get(key, "#FFFFFF")


@dataclass(frozen=True)
class LibraryPreset:
    """One browsable library card."""

    id: str
    kind: str            # transition | title | caption | effect | audio
    name: str
    category: str
    description: str = ""
    params: Dict[str, Any] = field(default_factory=dict)
    keywords: str = ""

    @property
    def subtitle(self) -> str:
        return str(self.params.get("subtitle") or self.category)


def _preset(pid, kind, name, category, description, params=None,
            keywords=""):
    return LibraryPreset(pid, kind, name, category, description,
                         dict(params or {}), keywords)


# ---------------------------------------------------------------------------
# Transitions: every entry in the canonical registry, categorized.
# (Registry currently holds 16 entries including the hard cut.)
# ---------------------------------------------------------------------------

_TRANSITION_CATEGORIES = {
    "cut": "Basic", "dissolve": "Basic",
    "slideleft": "Motion", "slideright": "Motion", "slideup": "Motion",
    "slidedown": "Motion", "whip": "Motion", "zoomin": "Motion",
    "wipeleft": "Reveal", "wiperight": "Reveal", "wipeup": "Reveal",
    "wipedown": "Reveal", "circleopen": "Reveal", "flash": "Reveal",
    "fadeblack": "Scene", "dipblack": "Scene",
}

_TRANSITION_NAMES = {
    "cut": "Hard Cut", "dissolve": "Dissolve",
    "fadeblack": "Fade to Black", "dipblack": "Dip to Black",
    "flash": "Flash", "slideleft": "Slide Left",
    "slideright": "Slide Right", "slideup": "Slide Up",
    "slidedown": "Slide Down", "wipeleft": "Wipe Left",
    "wiperight": "Wipe Right", "wipeup": "Wipe Up",
    "wipedown": "Wipe Down", "zoomin": "Zoom In", "whip": "Whip Pan",
    "circleopen": "Circle Open",
}

_TRANSITION_ORDER = [
    "cut", "dissolve",
    "slideleft", "slideright", "slideup", "slidedown", "whip", "zoomin",
    "wipeleft", "wiperight", "wipeup", "wipedown", "circleopen", "flash",
    "fadeblack", "dipblack",
]

TRANSITION_PRESETS: List[LibraryPreset] = [
    _preset(
        f"transition:{name}", "transition",
        _TRANSITION_NAMES.get(name, name.title()),
        _TRANSITION_CATEGORIES.get(name, "Basic"),
        f"{spec.description} {spec.story_use}",
        {"style": name, "duration": spec.default_duration,
         "subtitle": (f"{spec.default_duration:.2f}s"
                      if spec.default_duration else "instant")},
        keywords=f"{name} {spec.story_use}",
    )
    for name, spec in ((n, TRANSITIONS[n]) for n in _TRANSITION_ORDER)
]

# ---------------------------------------------------------------------------
# Titles: recap title templates. ``text`` is the editable default.
# Rendered through the existing caption/title ASS path (title_style).
# ---------------------------------------------------------------------------

TITLE_PRESETS: List[LibraryPreset] = [
    _preset("title:hook", "title", "Hook Title", "Recap",
            "Big opening hook over the first scene.",
            {"text": "He was never supposed to survive",
             "font_size": 72, "color_key": "caption_hi",
             "position": "center", "animation": "pop", "bold": True,
             "outline": 4, "duration": 3.0, "subtitle": "Center · pop"},
            keywords="hook opening intro big"),
    _preset("title:chapter", "title", "Chapter Card", "Recap",
            "Chapter / episode card between acts.",
            {"text": "Chapter 12 — The Gate Opens",
             "font_size": 60, "color_key": "paper",
             "position": "center", "animation": "fade", "bold": True,
             "outline": 3, "duration": 2.5, "subtitle": "Center · fade"},
            keywords="chapter episode act card"),
    _preset("title:lower-third", "title", "Lower-Third",
            "Character",
            "Name card for a character's first appearance.",
            {"text": "Kael — the exiled prince",
             "font_size": 46, "color_key": "paper",
             "position": "lower-left", "animation": "slide-up",
             "bold": True, "outline": 3, "duration": 3.5,
             "subtitle": "Lower-left · slide"},
            keywords="character name lower third introduction"),
    _preset("title:spoiler", "title", "Spoiler Warning", "Recap",
            "Warning card before a major reveal.",
            {"text": "SPOILER WARNING",
             "font_size": 64, "color_key": "rose",
             "position": "top", "animation": "fade", "bold": True,
             "outline": 4, "duration": 2.0, "subtitle": "Top · fade"},
            keywords="spoiler warning alert"),
    _preset("title:cliffhanger", "title", "Cliffhanger Card", "Recap",
            "End card that leaves the story hanging.",
            {"text": "To be continued...",
             "font_size": 66, "color_key": "paper",
             "position": "center", "animation": "fade", "bold": True,
             "outline": 3, "duration": 3.0, "subtitle": "Center · fade"},
            keywords="cliffhanger ending continued"),
    _preset("title:subscribe", "title", "Subscribe Outro", "Outro",
            "Closing call-to-action for the next part.",
            {"text": "Subscribe for Part 2",
             "font_size": 58, "color_key": "caption_hi",
             "position": "bottom", "animation": "pop", "bold": True,
             "outline": 4, "duration": 3.5, "subtitle": "Bottom · pop"},
            keywords="subscribe outro call to action end"),
    _preset("title:quote", "title", "Quote Card", "Character",
            "A character line, held on screen.",
            {"text": "\"I will come back for you.\"",
             "font_size": 52, "color_key": "text",
             "position": "center", "animation": "fade", "bold": False,
             "outline": 2, "duration": 3.0, "subtitle": "Center · fade"},
            keywords="quote dialogue line"),
    _preset("title:location", "title", "Location Tag", "Recap",
            "Small place / time tag in the corner.",
            {"text": "Three days later — the capital",
             "font_size": 42, "color_key": "teal",
             "position": "top", "animation": "slide-up", "bold": True,
             "outline": 3, "duration": 3.0, "subtitle": "Top · slide"},
            keywords="location time place tag meanwhile"),
]

# ---------------------------------------------------------------------------
# Captions: style presets stored in project settings["caption_style"]
# and honored by the ASS writer in core.editor.render.
# ---------------------------------------------------------------------------

CAPTION_PRESETS: List[LibraryPreset] = [
    _preset("caption:karaoke", "caption", "Karaoke", "Animated",
            "Words light up as the narration reaches them.",
            {"font_size": 58, "color_key": "paper",
             "highlight_key": "caption_hi", "position": "bottom",
             "bold": True, "outline": 3, "border_style": 1,
             "animation": "karaoke", "subtitle": "Word highlight"},
            keywords="karaoke highlight word animated"),
    _preset("caption:pop", "caption", "Pop-In", "Animated",
            "Each caption line pops in with a quick scale.",
            {"font_size": 60, "color_key": "caption_hi",
             "highlight_key": "caption_hi", "position": "bottom",
             "bold": True, "outline": 4, "border_style": 1,
             "animation": "pop", "subtitle": "Scale pop"},
            keywords="pop animated scale shorts"),
    _preset("caption:boxed", "caption", "Boxed", "Readable",
            "White text on a solid dark box; readable on bright panels.",
            {"font_size": 52, "color_key": "paper",
             "highlight_key": "caption_hi", "position": "bottom",
             "bold": True, "outline": 8, "border_style": 3,
             "animation": "none", "subtitle": "Solid box"},
            keywords="boxed background readable"),
    _preset("caption:minimal", "caption", "Minimal", "Readable",
            "Small, light captions that stay out of the art's way.",
            {"font_size": 44, "color_key": "text",
             "highlight_key": "caption_hi", "position": "bottom",
             "bold": False, "outline": 1, "border_style": 1,
             "animation": "none", "subtitle": "Small · light"},
            keywords="minimal clean small"),
    _preset("caption:bold-outline", "caption", "Bold Outline", "Readable",
            "Heavy outline for busy, high-detail panels.",
            {"font_size": 62, "color_key": "paper",
             "highlight_key": "amber", "position": "bottom",
             "bold": True, "outline": 6, "border_style": 1,
             "animation": "none", "subtitle": "Thick outline"},
            keywords="bold outline thick strong"),
    _preset("caption:center-hook", "caption", "Center Hook", "Animated",
            "Centered captions for vertical Shorts hooks.",
            {"font_size": 66, "color_key": "caption_hi",
             "highlight_key": "paper", "position": "center",
             "bold": True, "outline": 4, "border_style": 1,
             "animation": "pop", "subtitle": "Center · pop"},
            keywords="center shorts vertical hook"),
]

# ---------------------------------------------------------------------------
# Effects: stored on clip.effects, rendered via ffmpeg filters in
# core.render.long_video._effect_filters (+ blurred-background fill in
# core.editor.render). Every preset here is export-real.
# ---------------------------------------------------------------------------

EFFECT_PRESETS: List[LibraryPreset] = [
    _preset("effect:color-pop", "effect", "Color Pop", "Color",
            "Saturation and contrast lift for flat panels.",
            {"effects": {"saturation": 1.35, "contrast": 1.12},
             "subtitle": "Sat. + contrast"},
            keywords="color pop saturation vibrant"),
    _preset("effect:vignette", "effect", "Vignette", "Color",
            "Darkened corners that pull focus to the center.",
            {"effects": {"vignette": 0.7},
             "subtitle": "Dark corners"},
            keywords="vignette dark corners focus"),
    _preset("effect:shake", "effect", "Impact Shake", "Motion",
            "Short camera shake for hits and reveals.",
            {"effects": {"shake": 1.0},
             "subtitle": "Camera shake"},
            keywords="shake impact hit motion"),
    _preset("effect:zoom-punch", "effect", "Zoom Punch", "Motion",
            "Fast punch-in over the first third of a second.",
            {"effects": {"zoom_punch": 0.18},
             "subtitle": "Punch-in"},
            keywords="zoom punch in emphasis"),
    _preset("effect:blurred-bg", "effect", "Blurred Background", "Frame",
            "Blurred fill behind the panel instead of black bars.",
            {"effects": {"blurred_background": 1.0},
             "subtitle": "Blur fill"},
            keywords="blur background fill bars vertical"),
    _preset("effect:bw", "effect", "Black & White", "Color",
            "Full monochrome for flashbacks and grief beats.",
            {"effects": {"saturation": 0.0, "contrast": 1.08},
             "subtitle": "Monochrome"},
            keywords="black white monochrome flashback"),
    _preset("effect:warm", "effect", "Warm Grade", "Color",
            "Warm color balance for sunsets and memories.",
            {"effects": {"temperature": 0.8, "saturation": 1.1},
             "subtitle": "Warm balance"},
            keywords="warm grade sunset orange"),
    _preset("effect:cool", "effect", "Cool Grade", "Color",
            "Cool color balance for night and dread.",
            {"effects": {"temperature": -0.8, "saturation": 0.95},
             "subtitle": "Cool balance"},
            keywords="cool grade night blue"),
]

# ---------------------------------------------------------------------------
# Audio: only real files bundled in the repo (CC0 SFX + bundled music),
# plus an honest "add your file" BGM slot. Nothing pretends to exist.
# ---------------------------------------------------------------------------

_AUDIO_CATEGORIES = {
    "music": ("Music", "music", 0.18, True),
    "impacts": ("Impacts", "effects", 0.8, False),
    "cinematic-hits": ("Hits", "effects", 0.8, False),
    "whooshes": ("Whooshes", "effects", 0.7, False),
    "reverse-whooshes": ("Reverse", "effects", 0.7, False),
    "risers-and-fallers": ("Risers", "effects", 0.7, False),
}


def _pretty_audio_name(filename: str) -> str:
    stem = os.path.splitext(filename)[0]
    return stem.replace("-", " ").replace("_", " ").title()


def audio_presets(root: Optional[str] = None) -> List[LibraryPreset]:
    """Scan bundled audio; return presets only for files that exist."""
    if root is None:
        root = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(
                os.path.abspath(__file__)))), "assets")
    presets: List[LibraryPreset] = [
        _preset("audio:user-bgm", "audio", "Add Your BGM File", "Music",
                "Your own music file, ducked under narration. "
                "Click to choose a file — nothing is bundled here.",
                {"path": "", "bus": "music", "volume": 0.18,
                 "duck": True, "subtitle": "Add your file"},
                keywords="bgm music your file import ducking"),
    ]
    music_dir = os.path.join(root, "music")
    if os.path.isdir(music_dir):
        for filename in sorted(os.listdir(music_dir)):
            if os.path.splitext(filename)[1].lower() not in (
                    ".mp3", ".wav", ".m4a", ".flac", ".ogg"):
                continue
            presets.append(_preset(
                f"audio:music:{filename}", "audio",
                _pretty_audio_name(filename), "Music",
                "Bundled music track, ducked under narration.",
                {"path": os.path.join(music_dir, filename),
                 "bus": "music", "volume": 0.18, "duck": True,
                 "subtitle": "Music · ducked"},
                keywords="music bgm bed ducking"))
    sfx_dir = os.path.join(root, "sfx")
    if os.path.isdir(sfx_dir):
        folder_order = ["impacts", "whooshes", "risers-and-fallers",
                        "cinematic-hits", "reverse-whooshes"]
        folders = sorted(
            os.listdir(sfx_dir),
            key=lambda f: (folder_order.index(f)
                           if f in folder_order else 99, f))
        for folder in folders:
            category, bus, volume, duck = _AUDIO_CATEGORIES.get(
                folder, (folder.replace("-", " ").title(),
                         "effects", 0.7, False))
            folder_path = os.path.join(sfx_dir, folder)
            if not os.path.isdir(folder_path):
                continue
            for filename in sorted(os.listdir(folder_path)):
                if os.path.splitext(filename)[1].lower() not in (
                        ".wav", ".mp3", ".m4a", ".flac", ".ogg"):
                    continue
                presets.append(_preset(
                    f"audio:sfx:{folder}:{filename}", "audio",
                    _pretty_audio_name(filename), category,
                    f"Bundled CC0 sound effect ({category.lower()}).",
                    {"path": os.path.join(folder_path, filename),
                     "bus": bus, "volume": volume, "duck": duck,
                     "subtitle": category},
                    keywords=f"sfx {category.lower()} sound effect"))
    return presets


def presets_for(kind: str) -> List[LibraryPreset]:
    if kind == "transition":
        return list(TRANSITION_PRESETS)
    if kind == "title":
        return list(TITLE_PRESETS)
    if kind == "caption":
        return list(CAPTION_PRESETS)
    if kind == "effect":
        return list(EFFECT_PRESETS)
    if kind == "audio":
        return audio_presets()
    return []


def find_preset(preset_id: str) -> Optional[LibraryPreset]:
    kind = str(preset_id or "").split(":", 1)[0]
    for preset in presets_for(kind):
        if preset.id == preset_id:
            return preset
    return None


def categories_for(presets: Sequence[LibraryPreset]) -> List[str]:
    seen: List[str] = []
    for preset in presets:
        if preset.category not in seen:
            seen.append(preset.category)
    return seen


def filter_presets(presets: Sequence[LibraryPreset], query: str = "",
                   category: str = "", sort: str = "category"
                   ) -> List[LibraryPreset]:
    """Search + category filter + sort, shared by panel and tests."""
    needle = str(query or "").strip().lower()
    rows = []
    for preset in presets:
        if category and preset.category != category:
            continue
        if needle:
            haystack = (f"{preset.name} {preset.category} "
                        f"{preset.description} {preset.keywords}").lower()
            if not all(word in haystack for word in needle.split()):
                continue
        rows.append(preset)
    if sort == "name":
        rows.sort(key=lambda p: p.name.lower())
    elif sort == "category":
        # Stable: category groups in registry order, presets keep
        # their authored order inside each category.
        order = {name: i for i, name in enumerate(categories_for(presets))}
        rows.sort(key=lambda p: order.get(p.category, 99))
    return rows


# ---------------------------------------------------------------------------
# Apply logic (pure model operations; UI wraps these in undo commands)
# ---------------------------------------------------------------------------

def base_clips(timeline: Timeline) -> List[TimelineClip]:
    return sorted(
        (c for c in timeline.clips if c.role == "video" and c.track == 0),
        key=lambda c: c.start)


def boundary_clip(timeline: Timeline, at_time: Optional[float] = None,
                  selected_id: Optional[int] = None
                  ) -> Optional[TimelineClip]:
    """Incoming clip of the boundary to edit.

    Priority: nearest boundary to ``at_time`` (drop/playhead), else the
    selected base clip (or the next one when the first clip is
    selected), else the second clip.
    """
    clips = base_clips(timeline)
    if len(clips) < 2:
        return None
    if at_time is not None:
        return min(clips[1:], key=lambda c: abs(c.start - float(at_time)))
    if selected_id is not None:
        for index, clip in enumerate(clips):
            if clip.id == selected_id:
                return clip if index > 0 else clips[1]
    return clips[1]


def apply_transition(timeline: Timeline, preset: LibraryPreset,
                     duration: Optional[float] = None,
                     at_time: Optional[float] = None,
                     selected_id: Optional[int] = None
                     ) -> Optional[TimelineClip]:
    """Store a transition on the boundary's incoming clip (export path
    reads ``clip.transition`` / ``clip.transition_style``)."""
    clip = boundary_clip(timeline, at_time=at_time,
                         selected_id=selected_id)
    if clip is None:
        return None
    style = normalize_transition(preset.params.get("style", "dissolve"))
    if duration is None:
        duration = float(preset.params.get("duration", 0.4) or 0.0)
    clip.transition_style = style
    clip.transition = 0.0 if style == "cut" else max(0.05, float(duration))
    return clip


def title_style(preset: LibraryPreset,
                colors: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    params = preset.params
    return {
        "preset": preset.id,
        "font_size": int(params.get("font_size", 54)),
        "color": resolve_color(str(params.get("color_key", "paper")),
                               colors),
        "position": str(params.get("position", "center")),
        "animation": str(params.get("animation", "fade")),
        "bold": bool(params.get("bold", True)),
        "outline": int(params.get("outline", 3)),
    }


def create_title_clip(preset: LibraryPreset, at_time: float,
                      text: Optional[str] = None,
                      duration: Optional[float] = None,
                      colors: Optional[Dict[str, str]] = None
                      ) -> TimelineClip:
    """Title clip on the caption track; export renders it via the
    existing ASS title path (``effects["title_style"]``)."""
    return TimelineClip(
        source_path="", start=max(0.0, float(at_time)),
        duration=max(0.3, float(
            duration if duration is not None
            else preset.params.get("duration", 3.0))),
        track=3, name=preset.name, media_type="caption", role="caption",
        text=(text if text is not None
              else str(preset.params.get("text", preset.name))).strip(),
        effects={"title_style": title_style(preset, colors),
                 "library_preset": preset.id})


def caption_style(preset: LibraryPreset,
                  colors: Optional[Dict[str, str]] = None
                  ) -> Dict[str, Any]:
    params = preset.params
    return {
        "preset": preset.id,
        "font_size": int(params.get("font_size", 54)),
        "color": resolve_color(str(params.get("color_key", "paper")),
                               colors),
        "highlight": resolve_color(
            str(params.get("highlight_key", "caption_hi")), colors),
        "position": str(params.get("position", "bottom")),
        "bold": bool(params.get("bold", True)),
        "outline": int(params.get("outline", 3)),
        "border_style": int(params.get("border_style", 1)),
        "animation": str(params.get("animation", "none")),
    }


def apply_caption_style(settings: Dict[str, Any], preset: LibraryPreset,
                        colors: Optional[Dict[str, str]] = None
                        ) -> Dict[str, Any]:
    """Store the chosen caption style where export already reads it."""
    style = caption_style(preset, colors)
    settings["caption_style"] = style
    return style


def apply_effect(clip: TimelineClip, preset: LibraryPreset) -> TimelineClip:
    clip.effects.update(copy.deepcopy(preset.params.get("effects") or {}))
    applied = list(clip.effects.get("library_effects") or [])
    if preset.id not in applied:
        applied.append(preset.id)
    clip.effects["library_effects"] = applied
    return clip


def clip_at(timeline: Timeline, at_time: float,
            track: Optional[int] = None) -> Optional[TimelineClip]:
    """Picture clip under a drop point (for effect drops)."""
    candidates = [
        c for c in timeline.clips
        if c.role == "video" and c.track in (0, 1)
        and c.start <= float(at_time) < c.end
        and (track is None or c.track == track)]
    if not candidates and track is not None:
        return clip_at(timeline, at_time, track=None)
    return candidates[0] if candidates else None


def create_audio_clip(preset: LibraryPreset, at_time: float,
                      duration: float,
                      path: Optional[str] = None) -> TimelineClip:
    """Audio clip on the audio track with bus/volume/ducking preset."""
    source = path or str(preset.params.get("path") or "")
    return TimelineClip(
        source_path=source, start=max(0.0, float(at_time)),
        duration=max(0.1, float(duration)), track=2,
        name=preset.name, media_type="audio", role="audio",
        linked_audio=source,
        volume=float(preset.params.get("volume", 0.7)),
        duck=bool(preset.params.get("duck", False)),
        duck_level=0.35,
        audio_bus=str(preset.params.get("bus", "effects")),
        effects={"library_preset": preset.id})
