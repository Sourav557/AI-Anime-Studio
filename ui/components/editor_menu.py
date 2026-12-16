"""Editor menu bar: File / Edit / Tools / View / Help (M3 shell).

Every item is wired to a real action key handled by the main window;
nothing here is decorative. Single-key Assemble bindings (S, Shift+Del,
\\) are shown as menu hint text only: the real QShortcut lives on the
timeline widget so typing in text fields is never stolen.
"""
import os

from PySide6.QtCore import Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QMenuBar, QMenu


class EditorMenuBar(QMenuBar):
    triggered = Signal(str)
    recentSelected = Signal(str)

    def __init__(self, theme="dark", parent=None):
        super().__init__(parent)
        self.setObjectName("editorMenuBar")
        self.setNativeMenuBar(False)
        # 36px: at 30px the QSS item padding clips the labels.
        self.setFixedHeight(36)
        self.theme_name = theme
        self._actions = {}
        self._build()

    def _action(self, menu, key, text, shortcut=None, checkable=False,
                checked=False, hint=None, tooltip=None):
        action = QAction(text + (f"\t{hint}" if hint else ""), self)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
        action.setCheckable(checkable)
        action.setChecked(checked)
        if tooltip:
            action.setToolTip(tooltip)
        action.triggered.connect(
            lambda checked=False, k=key: self.triggered.emit(k))
        menu.addAction(action)
        self._actions[key] = action
        return action

    def action_for(self, key):
        return self._actions.get(key)

    def _build(self):
        # ------------------------------------------------------------ File
        file_menu = self.addMenu("&File")
        self._action(file_menu, "file.new", "&New Project...", "Ctrl+N")
        self._action(file_menu, "file.open", "&Open Project...", "Ctrl+O")
        self._recents_menu = file_menu.addMenu("Recent Projects")
        self._recents_menu.aboutToShow.connect(self._refresh_recents)
        file_menu.addSeparator()
        self._action(file_menu, "file.import", "&Import Media...", "Ctrl+I")
        self._action(file_menu, "file.save", "&Save Project", "Ctrl+S")
        self._action(file_menu, "file.save_as", "Save a Copy...",
                     "Ctrl+Shift+S")
        file_menu.addSeparator()
        export_menu = file_menu.addMenu("&Export")
        self._action(export_menu, "export.video", "Render Long Video",
                     "Ctrl+R")
        self._action(export_menu, "export.shorts", "Export Shorts")
        self._action(export_menu, "export.thumbs", "Export Thumbnails")
        export_menu.addSeparator()
        self._action(export_menu, "export.open", "Open Output Folder")
        file_menu.addSeparator()
        self._action(file_menu, "project.settings", "Project Settings...")
        self._action(file_menu, "file.preferences", "Preferences...",
                     "Ctrl+,")
        self._action(file_menu, "project.info", "Project Info")
        file_menu.addSeparator()
        self._action(file_menu, "file.exit", "E&xit", "Ctrl+Q")

        # ------------------------------------------------------------ Edit
        edit_menu = self.addMenu("&Edit")
        self._undo = self._action(edit_menu, "edit.undo", "&Undo", "Ctrl+Z")
        self._redo = self._action(edit_menu, "edit.redo", "&Redo", "Ctrl+Y")
        self._undo.setEnabled(False)
        self._redo.setEnabled(False)
        edit_menu.addSeparator()
        self._action(edit_menu, "edit.cut", "Cu&t", "Ctrl+X")
        self._action(edit_menu, "edit.copy", "&Copy", "Ctrl+C")
        self._action(edit_menu, "edit.paste", "&Paste", "Ctrl+V")
        self._action(edit_menu, "edit.delete", "Delete Segment")
        self._action(edit_menu, "edit.select_all", "Select &All", "Ctrl+A")
        edit_menu.addSeparator()
        self._action(edit_menu, "edit.split", "Split at Playhead",
                     hint="S")
        self._action(edit_menu, "edit.ripple_delete", "Ripple Delete",
                     hint="Shift+Delete")
        self._action(edit_menu, "edit.auto_edit", "Auto Edit...")
        edit_menu.addSeparator()
        self._action(edit_menu, "edit.adjustment",
                     "Add Adjustment Layer")
        self._action(edit_menu, "edit.compound",
                     "Create Compound Clip",
                     tooltip="Group the selected timeline clips into "
                             "one nested clip")
        self._action(edit_menu, "edit.compound_expand",
                     "Expand Compound Clip")

        # ----------------------------------------------------------- Tools
        tools_menu = self.addMenu("&Tools")
        for key, label in (
                ("tools.transitions", "&Transitions Library"),
                ("tools.titles", "T&itles Library"),
                ("tools.captions", "&Captions Library"),
                ("tools.effects", "&Effects Library"),
                ("tools.audio", "A&udio Library")):
            self._action(tools_menu, key, label)
        tools_menu.addSeparator()
        self._action(tools_menu, "tools.color", "Color (Inspector)")
        self._action(tools_menu, "tools.speed", "Speed (Inspector)")
        tools_menu.addSeparator()

        script_menu = tools_menu.addMenu("Script")
        self._action(script_menu, "script.analyze",
                     "Ingest && Analyze Source")
        self._action(script_menu, "script.brief", "Generate Story Brief")
        self._action(script_menu, "script.bible", "Edit Story Bible")
        self._action(script_menu, "script.facts", "Extract Scene Facts")
        self._action(script_menu, "script.write", "Write Narration")
        self._action(script_menu, "script.rewrite",
                     "Rewrite Selected Narration")
        script_menu.addSeparator()
        self._action(script_menu, "script.import", "Import Script...",
                     "Ctrl+Shift+I")
        self._action(script_menu, "script.save", "Save Script Edits",
                     "Ctrl+Alt+S")
        self._action(script_menu, "script.export", "Export Review Data")
        script_menu.addSeparator()
        self._action(script_menu, "script.validate", "Recheck Script")
        self._action(script_menu, "script.critic", "Critique Script")
        self._action(script_menu, "script.approve", "Approve Script",
                     "Ctrl+Return")

        generate_menu = tools_menu.addMenu("Generate")
        self._action(generate_menu, "gen.transcribe", "Transcribe Audio",
                     "Ctrl+T")
        self._action(generate_menu, "gen.analyze", "Analyze Story Beats")
        self._action(generate_menu, "gen.outline", "Generate Story Brief")
        self._action(generate_menu, "gen.script", "Write Narration")
        self._action(generate_menu, "gen.rewrite",
                     "Rewrite Selected Narration")
        self._action(generate_menu, "gen.voice", "Generate Voice")
        generate_menu.addSeparator()
        self._action(generate_menu, "gen.shorts", "Generate Shorts")
        self._action(generate_menu, "gen.thumbs", "Generate Thumbnails")
        self._action(generate_menu, "gen.seo", "Generate SEO Metadata")
        generate_menu.addSeparator()
        # No F5 here: F5 is the Assemble play shortcut in the main
        # window, and duplicate QAction shortcuts disable each other.
        self._action(generate_menu, "gen.full", "Run Full Pipeline")
        self._action(generate_menu, "gen.storycore", "StoryCore Recap...")

        project_menu = tools_menu.addMenu("Project")
        self._action(project_menu, "project.ingest", "Re-ingest Source")
        self._action(project_menu, "project.transcribe",
                     "Re-transcribe Source")
        self._action(project_menu, "project.clear_cache", "Clear Cache")

        # ------------------------------------------------------------ View
        view_menu = self.addMenu("&View")
        self._action(view_menu, "view.home", "Home / Launcher")
        view_menu.addSeparator()
        self._action(view_menu, "view.ingest", "Media && Import", "Ctrl+1")
        self._action(view_menu, "view.script", "Script && Segments",
                     "Ctrl+2")
        self._action(view_menu, "view.voice", "Voice Studio", "Ctrl+3")
        self._action(view_menu, "view.assemble", "Timeline", "Ctrl+4")
        self._action(view_menu, "view.export", "SEO && Export", "Ctrl+5")
        view_menu.addSeparator()
        self._action(view_menu, "view.shorts", "Shorts")
        self._action(view_menu, "view.thumbs", "Thumbnails")
        self._action(view_menu, "view.diag", "Diagnostics")
        self._action(view_menu, "view.settings", "Settings")
        view_menu.addSeparator()
        self._action(view_menu, "view.zoom_fit", "Zoom to Fit",
                     hint="\\")
        self._snap = self._action(view_menu, "view.snap", "Snap",
                                  checkable=True, checked=True)
        self._pipeline = self._action(
            view_menu, "view.pipeline", "Pipeline Panel",
            checkable=True, checked=True)
        self._activity = self._action(
            view_menu, "view.activity", "Activity Panel",
            checkable=True, checked=True)
        self._theme = self._action(view_menu, "view.theme",
                                   "Switch to Light Theme")
        self._action(view_menu, "view.command", "Command Palette",
                     hint="Ctrl+K")
        self._action(view_menu, "view.fullscreen", "Full Screen", "F11")

        # ------------------------------------------------------------ Help
        help_menu = self.addMenu("&Help")
        self._action(help_menu, "help.quick", "Quick Start", "F1")
        self._action(help_menu, "help.shortcuts", "Keyboard Shortcuts")
        help_menu.addSeparator()
        self._action(help_menu, "help.diag", "Run Diagnostics")
        self._action(help_menu, "help.about", "About Anime AI Studio")
        self._menus = {menu.title(): menu
                       for menu in self.findChildren(QMenu)}

    def _refresh_recents(self):
        self._recents_menu.clear()
        try:
            from ui.components.home_view import _read_paths, describe_project
            paths = [p for p in _read_paths() if os.path.isfile(p)]
        except Exception:
            paths = []
        meaningful = []
        for path in paths:
            info = describe_project(path)
            if info.get("is_default") and not info.get("has_content"):
                continue
            meaningful.append((info, path))
        if not meaningful:
            empty = self._recents_menu.addAction("No recent projects")
            empty.setEnabled(False)
            return
        for info, path in meaningful[:10]:
            action = self._recents_menu.addAction(
                info["name"] or os.path.basename(path))
            action.triggered.connect(
                lambda checked=False, p=path: self.recentSelected.emit(p))

    def set_undo_enabled(self, undo: bool, redo: bool):
        self._undo.setEnabled(undo)
        self._redo.setEnabled(redo)

    def set_activity_checked(self, visible: bool):
        self._activity.setChecked(visible)

    def set_pipeline_checked(self, visible: bool):
        self._pipeline.setChecked(visible)

    def menu(self, title: str):
        return self._menus.get(title)

    def set_snap_checked(self, enabled: bool):
        self._snap.setChecked(bool(enabled))

    def set_theme_label(self, theme: str):
        self._theme.setText(
            "Switch to Dark Theme" if theme == "light"
            else "Switch to Light Theme")
