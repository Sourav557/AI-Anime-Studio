"""Ingest every imported source: videos, images, PDF and CBZ/ZIP chapters."""
import logging
import os
import re
import zipfile
from typing import Callable, List, Optional

from core.ingest_comic import slice_panels_with_boxes
from core.ingest_video import ingest_video
from core.pdf_ingest import pdf_to_images
from core.project import Audio, Dialogue, Project, Segment, Visual

logger = logging.getLogger(__name__)

VIDEO_EXT = (".mp4", ".avi", ".mov", ".mkv", ".webm", ".m4v")
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
PDF_EXT = (".pdf",)
ARCHIVE_EXT = (".cbz", ".zip")


def natural_key(name: str):
    """Sort key so page2 comes before page10 (chapter page order)."""
    return [int(part) if part.isdigit() else part.lower()
            for part in re.split(r"(\d+)", os.path.basename(name))]


def source_kind(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext in VIDEO_EXT:
        return "video"
    if ext in IMAGE_EXT:
        return "image"
    if ext in PDF_EXT:
        return "pdf"
    if ext in ARCHIVE_EXT:
        return "archive"
    return ""


def expand_sources(paths: List[str]) -> List[str]:
    sources: List[str] = []
    for path in paths:
        if os.path.isdir(path):
            for name in sorted(os.listdir(path), key=natural_key):
                child = os.path.join(path, name)
                if os.path.isfile(child) and source_kind(child):
                    sources.append(child)
        elif os.path.isfile(path) and source_kind(path):
            sources.append(path)
    seen = set()
    return [p for p in sources if not (p in seen or seen.add(p))]


def archive_to_images(archive_path: str,
                      output_root: str = None) -> List[str]:
    """Extract page images from a CBZ/ZIP chapter in natural page order."""
    if not os.path.exists(archive_path):
        raise FileNotFoundError(f"Archive not found: {archive_path}")
    if output_root is None:
        from core.paths import data_dir
        output_root = os.path.join(data_dir(), "archive_pages")
    stem = re.sub(r"[^A-Za-z0-9_.-]+", "_",
                  os.path.splitext(os.path.basename(archive_path))[0])
    out_dir = os.path.join(output_root, stem)
    os.makedirs(out_dir, exist_ok=True)
    try:
        archive = zipfile.ZipFile(archive_path)
    except zipfile.BadZipFile as exc:
        raise ValueError(
            f"Could not open archive (corrupt or not a ZIP/CBZ): "
            f"{archive_path}") from exc
    pages: List[str] = []
    with archive:
        names = [name for name in archive.namelist()
                 if not name.endswith("/")
                 and "__MACOSX" not in name
                 and os.path.splitext(name)[1].lower() in IMAGE_EXT]
        for name in sorted(names, key=natural_key):
            # Flatten to basename: never trust archive paths (zip-slip).
            out_path = os.path.join(out_dir, os.path.basename(name))
            data = archive.read(name)
            if len(data) > 64 * 1024 * 1024:
                raise ValueError(f"Archive page too large (>64 MB): {name}")
            with open(out_path, "wb") as handle:
                handle.write(data)
            pages.append(out_path)
    if not pages:
        raise ValueError(f"No page images found in archive: {archive_path}")
    logger.info("Extracted %d pages from %s", len(pages), archive_path)
    return pages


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
    from core.paths import data_dir
    out_dir = os.path.join(
        data_dir(), "panels",
        f"src{source_index:02d}_{chapter}_{stem}_p{page_index:03d}")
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
    unsupported = [
        os.path.basename(path) for path in project.source_files
        if os.path.isfile(path) and not source_kind(path)]
    if not sources:
        detail = (f" Unsupported file(s): {', '.join(unsupported[:5])}."
                  if unsupported else "")
        raise ValueError(
            "No supported sources. Import video, images, PDF or CBZ/ZIP "
            f"chapters first.{detail}")
    kinds = {source_kind(path) for path in sources}
    has_video = "video" in kinds
    has_pages = bool(kinds & {"image", "pdf", "archive"})
    if has_video and has_pages:
        raise ValueError(
            "A project cannot mix video and comic/PDF sources. "
            "Use one project for video recaps and another for comic chapters.")

    total = len(sources)
    segments: List[Segment] = []
    warnings: List[str] = [
        f"Skipped unsupported file: {name}" for name in unsupported]
    next_id = 1
    for source_index, source in enumerate(sources, start=1):
        kind = source_kind(source)
        # One corrupt page/chapter must not lose the whole import: record
        # the failure, keep going, and surface it in ingest_warnings.
        try:
            if kind == "video":
                def local_progress(value, idx=source_index):
                    if on_progress:
                        on_progress(((idx - 1) + value / 100.0) / total * 100.0)
                new_segments = _video_segments(
                    source, next_id, local_progress, settings=project.settings)
            else:
                if kind == "pdf":
                    pages = pdf_to_images(source)
                elif kind == "archive":
                    pages = archive_to_images(source)
                else:
                    pages = [source]
                new_segments = []
                for page_index, page in enumerate(pages, start=1):
                    try:
                        page_segments = _comic_segments(
                            page, source_index, page_index,
                            next_id + len(new_segments),
                            os.path.basename(source),
                            settings=project.settings)
                    except Exception as exc:
                        warnings.append(
                            f"{os.path.basename(source)} page {page_index}: {exc}")
                        continue
                    if not page_segments:
                        warnings.append(
                            f"{os.path.basename(source)} page {page_index}: "
                            "no panels detected (blank page?) — page skipped. "
                            "Use Detection Review to add panels manually.")
                    new_segments.extend(page_segments)
        except Exception as exc:
            warnings.append(f"{os.path.basename(source)}: {exc}")
            new_segments = []
        segments.extend(new_segments)
        next_id += len(new_segments)
        if on_progress:
            on_progress(source_index / total * 100.0)

    project.settings["ingest_warnings"] = warnings
    if not segments:
        detail = ("; ".join(warnings[:3])) if warnings else "no panels/scenes found"
        raise ValueError(f"No segments were produced from the imported sources: {detail}")
    project.segments = segments
    project.source_type = "anime" if has_video else "comic"
    project.settings["script_approved"] = False
    logger.info("Ingested %d segments from %d sources", len(segments), total)
    return len(segments)
