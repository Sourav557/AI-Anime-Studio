"""Regression tests for panel detection + comic/PDF/CBZ ingest pipeline.

Synthetic pages with known ground truth: the old default detector only
split on horizontal white bands, so side-by-side panels merged, dark
webtoons collapsed to one box, and blank pages produced a fake panel.
"""
import os
import zipfile

import pytest
from PIL import Image, ImageDraw

from core.ingest_sources import (
    archive_to_images, expand_sources, ingest_project_sources, natural_key,
    source_kind)
from core.perception.panels import get_panel_detector
from core.project import Project


def _panel(draw, box, fill):
    x, y, w, h = box
    draw.rectangle([x, y, x + w, y + h], fill=fill, outline=(20, 20, 20), width=3)
    for i in range(12):
        cx = x + 30 + (i * 67) % max(40, w - 60)
        cy = y + 30 + (i * 91) % max(40, h - 60)
        draw.ellipse([cx, cy, cx + 36, cy + 36], fill=(60, 60, 140))
    draw.rectangle([x + w // 3 - 70, y + 30, x + w // 3 + 70, y + 80],
                   fill=(255, 255, 255), outline=(30, 30, 30), width=2)


def _page(path, size, panels, bg=(255, 255, 255)):
    img = Image.new("RGB", size, bg)
    draw = ImageDraw.Draw(img)
    fills = [(170, 150, 190), (190, 170, 150), (150, 190, 170),
             (170, 190, 210), (210, 170, 180), (180, 200, 160)]
    for i, box in enumerate(panels):
        _panel(draw, box, fills[i % len(fills)])
    img.save(path)
    return str(path)


GRID = [(40, 40, 440, 420), (520, 40, 440, 420), (40, 500, 440, 420),
        (520, 500, 440, 420), (40, 960, 440, 400), (520, 960, 440, 400)]


def test_default_detector_splits_side_by_side_grid(tmp_path):
    page = _page(tmp_path / "grid.png", (1000, 1400), GRID)
    boxes = get_panel_detector({}).detect(page)
    assert len(boxes) == 6
    # LTR reading order: top-left, top-right, ...
    assert boxes[0].x < boxes[1].x and boxes[0].y == boxes[1].y


def test_rtl_reading_order(tmp_path):
    page = _page(tmp_path / "grid.png", (1000, 1400), GRID)
    boxes = get_panel_detector(
        {"panel_reading_order": "rtl"}).detect(page)
    assert len(boxes) == 6
    assert boxes[0].x > boxes[1].x  # manga: right panel first


def test_dark_webtoon_strip_splits(tmp_path):
    panels = [(60, 40 + i * 620, 680, 540) for i in range(6)]
    page = _page(tmp_path / "dark.png", (800, 3800), panels, bg=(12, 12, 12))
    boxes = get_panel_detector({}).detect(page)
    assert len(boxes) == 6
    assert [b.y for b in boxes] == sorted(b.y for b in boxes)


def test_blank_page_yields_no_panels(tmp_path):
    page = _page(tmp_path / "blank.png", (1000, 1400), [])
    assert get_panel_detector({}).detect(page) == []


def test_splash_page_is_one_panel(tmp_path):
    page = _page(tmp_path / "splash.png", (1000, 1400), [(0, 0, 1000, 1400)])
    boxes = get_panel_detector({}).detect(page)
    assert len(boxes) == 1


def test_low_contrast_scan_splits(tmp_path):
    img = Image.new("RGB", (1000, 1400), (242, 242, 242))
    draw = ImageDraw.Draw(img)
    for (x, y, w, h) in [(40, 40, 440, 640), (520, 40, 440, 640),
                         (40, 720, 920, 640)]:
        draw.rectangle([x, y, x + w, y + h], fill=(222, 222, 222),
                       outline=(190, 190, 190), width=2)
        for i in range(10):
            cx, cy = x + 40 + i * 37 % (w - 80), y + 40 + i * 53 % (h - 80)
            draw.ellipse([cx, cy, cx + 30, cy + 30], fill=(198, 198, 198))
    path = tmp_path / "low.png"
    img.save(path)
    assert len(get_panel_detector({}).detect(str(path))) == 3


def test_corrupt_image_clear_error(tmp_path):
    path = tmp_path / "corrupt.jpg"
    path.write_bytes(b"not an image" * 20)
    with pytest.raises(ValueError, match="corrupt or unsupported"):
        get_panel_detector({}).detect(str(path))


def test_natural_page_order():
    names = ["page10.png", "page2.png", "page1.png"]
    assert sorted(names, key=natural_key) == [
        "page1.png", "page2.png", "page10.png"]


def test_cbz_ingest_with_corrupt_page(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    grid = _page(tmp_path / "grid.png", (1000, 1400), GRID)
    archive = tmp_path / "chapter.cbz"
    with zipfile.ZipFile(archive, "w") as z:
        z.write(grid, "page10.png")
        z.write(grid, "page2.png")
        z.writestr("page3.jpg", b"broken")
    assert source_kind(str(archive)) == "archive"
    pages = archive_to_images(str(archive), str(tmp_path / "pages"))
    assert [os.path.basename(p) for p in pages] == [
        "page2.png", "page3.jpg", "page10.png"]
    project = Project(name="cbz")
    project.source_files = [str(archive)]
    count = ingest_project_sources(project)
    assert count == 12  # two good grid pages, corrupt page skipped
    assert any("page 2" in w for w in project.settings["ingest_warnings"])


def test_unsupported_and_corrupt_sources_do_not_lose_import(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    grid = _page(tmp_path / "grid.png", (1000, 1400), GRID)
    song = tmp_path / "song.mp3"
    song.write_bytes(b"ID3")
    bad_pdf = tmp_path / "bad.pdf"
    bad_pdf.write_bytes(b"%PDF- garbage")
    project = Project(name="mixed")
    project.source_files = [str(bad_pdf), grid, str(song)]
    assert ingest_project_sources(project) == 6
    warnings = " ".join(project.settings["ingest_warnings"])
    assert "song.mp3" in warnings and "bad.pdf" in warnings


def test_only_unsupported_source_error_names_file(tmp_path):
    song = tmp_path / "song.mp3"
    song.write_bytes(b"ID3")
    project = Project(name="x")
    project.source_files = [str(song)]
    with pytest.raises(ValueError, match="song.mp3"):
        ingest_project_sources(project)


def test_expand_folder_natural_order(tmp_path):
    for name in ("page10.png", "page2.png", "page1.png"):
        Image.new("RGB", (50, 50)).save(tmp_path / name)
    found = [os.path.basename(p) for p in expand_sources([str(tmp_path)])]
    assert found == ["page1.png", "page2.png", "page10.png"]
