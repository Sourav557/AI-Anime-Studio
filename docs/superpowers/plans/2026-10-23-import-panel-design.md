# CapCut/Filmora Style Import Panel Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Create a professional import panel matching CapCut/Filmora in `ui/components/import_panel.py` with dark theme (`#1e1e1e`), 3-tab media library (Video, Audio, Images), drag-and-drop dropzone, and grid/list view toggle.

**Architecture:** A new PySide6 widget `ImportPanel` providing media import, categorized tabs, search filter, thumbnail grid/list views, and signal emission when media is selected or imported. Integrated into the main UI asset board/stage rail.

**Tech Stack:** Python 3.11, PySide6, OpenCV/FFmpeg utils for media thumbnail extraction.

**Spec:** Option 1: CapCut/Filmora style import interface.

## Global Constraints
- Python 3.11, PySide6 (NOT PyQt6).
- Dark theme `#1e1e1e` background with clean professional styling.
- Zero Qt imports in `core/`.
- Every module gets a pytest test.

## Review Focus
1. Large file drag-and-drop handling without UI freeze (use worker/threaded loading if needed or clean file dialog).
2. Missing or corrupted media file handling during thumbnail generation.
3. Tab switching state retention (search query and scroll position).
4. Empty state visual messaging when no media is imported.
5. Thumbnail caching and memory management.

---

### Task 1: Create Import Panel Widget & Tests

**Files:**
- Create: `ui/components/import_panel.py`
- Test: `tests/test_import_panel.py`

**Interfaces:**
- Consumes: None
- Produces: `ImportPanel` PySide6 widget with signals `media_imported(list)` and `media_selected(str)`.

- [ ] **Step 1: Write the failing test for `ImportPanel`**

```python
import sys
import pytest
from PySide6.QtWidgets import QApplication
from ui.components.import_panel import ImportPanel

@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app

def test_import_panel_initialization(qapp):
    panel = ImportPanel()
    assert panel is not None
    assert panel.media_list is not None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_import_panel.py -v`
Expected: FAIL with ModuleNotFoundError or ImportError

- [ ] **Step 3: Implement `ImportPanel` in `ui/components/import_panel.py`**

Create professional import panel with `#1e1e1e` dark theme, tabs (All, Video, Audio, Images), drag-and-drop zone, search bar, and grid/list toggle.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_import_panel.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add ui/components/import_panel.py tests/test_import_panel.py
git commit -m "feat: implement professional CapCut/Filmora style ImportPanel"
```
