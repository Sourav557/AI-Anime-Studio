"""Ingest every imported source: multiple videos, images, and PDF chapters."""
import logging
import os
from typing import Callable, List, Optional

from core.ingest_comic import slice_panels_with_boxes
from core.ingest_video import ingest_video
from core.pdf_ingest import pdf_to_images
from core.project import Audio, Dialogue, Project, Segment, Visual

logger = logging.getLogger(__name__)

VIDEO_EXT = (".mp4", ".avi", ".mov", ".mkv", ".webm", ".m4v")
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
PDF_EXT = (".pdf",)


def source_kind(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext in VIDEO_EXT:
        return "video"
    if ext in IMAGE_EXT:
        return "image"
    if ext in PDF_EXT:
        return "pdf"
    return ""


def expand_sources(paths: List[str]) -> List[str]:
    sources: List[str] = []
    for path in paths:
        if os.path.isdir(path):
            for name in sorted(os.listdir(path)):
                child = os.path.join(path, name)
                if os.path.isfile(child) and source_kind(child):
                    sources.append(child)
        elif os.path.isfile(path) and source_kind(path):
            sources.append(path)
    seen = set()
    return [p for p in sources if not (p in seen or seen.add(p))]


def _video_segments(
    path: str,
    start_id: int,
    on_progress: Optional[Callable[[float], None]],
    settings: Optional[dict] = None,
) -> List[Segment]:
    raw = ingest_video(path, on_progress=on_progress, settings=settings)
    segments = []
    for index, data in enumerate(raw, start=start_id):
        segments.append(Segment(
            id=index,
            visual=Visual(**data["visual"]),
            dialogue=[Dialogue(**d) for d in data["dialogue"]],
            analysis=data["analysis"],
            narration=data["narration"],
            word_budget=data["word_budget"],
            audio=Audio(**data["audio"]),
            characters=data["characters"],
            hook_score=data["hook_score"],
            user_edited=data["user_edited"],
            source_label=os.path.basename(path),
            source_path=path,
        ))
    return segments


def _comic_segments(
    page: str,
    source_index: int,
    page_index: int,
    start_id: int,
    source_label: str,
    settings: Optional[dict] = None,
) -> List[Segment]:
    stem = os.path.splitext(os.path.basename(page))[0]
    chapter = os.path.basename(os.path.dirname(page)) or source_label
    out_dir = os.path.join(
        "samples", "panels", f"src{source_index:02d}_{chapter}_{stem}_p{page_index:03d}")
    panels, boxes = slice_panels_with_boxes(page, out_dir, settings=settings)
    if source_label.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
        display_label = source_label
    else:
        display_label = f"{source_label} · page {page_index}"
    segments = []
    for index, (panel, box) in enumerate(zip(panels, boxes), start=start_id):
        segments.append(Segment(
            id=index,
            visual=Visual(type="image", file=panel, start=0.0, end=5.0),
            analysis="",
            narration="",
            word_budget=15,
            source_label=display_label,
            source_path=page,
            panel_confidence=box.confidence,
            panel_bbox=[box.x, box.y, box.width, box.height],
        ))
    return segments


def ingest_project_sources(
    project: Project,
    on_progress: Optional[Callable[[float], None]] = None,
) -> int:
    """Replace project segments with ingestion results for every source."""
    sources = expand_sources(project.source_files)
    if not sources:
        raise ValueError("No supported sources. Import video, images, or PDF chapters first.")
    kinds = {source_kind(path) for path in sources}
    has_video = "video" in kinds
    has_pages = bool(kinds & {"image", "pdf"})
    if has_video and has_pages:
        raise ValueError(
            "A project cannot mix video and comic/PDF sources. "
            "Use one project for video recaps and another for comic chapters.")

    total = len(sources)
    segments: List[Segment] = []
    next_id = 1
    for source_index, source in enumerate(sources, start=1):
        kind = source_kind(source)
        if kind == "video":
            def local_progress(value, idx=source_index):
                if on_progress:
                    on_progress(((idx - 1) + value / 100.0) / total * 100.0)
            new_segments = _video_segments(
                source, next_id, local_progress, settings=project.settings)
        else:
            pages = pdf_to_images(source) if kind == "pdf" else [source]
            new_segments = []
            for page_index, page in enumerate(pages, start=1):
                new_segments.extend(
                    _comic_segments(
                        page, source_index, page_index,
                        next_id + len(new_segments), os.path.basename(source),
                        settings=project.settings))
        segments.extend(new_segments)
        next_id += len(new_segments)
        if on_progress:
            on_progress(source_index / total * 100.0)

    if not segments:
        raise ValueError("No segments were produced from the imported sources.")
    project.segments = segments
    project.source_type = "anime" if has_video else "comic"
    project.settings["script_approved"] = False
    logger.info("Ingested %d segments from %d sources", len(segments), total)
    return len(segments)
