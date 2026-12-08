"""Script Studio: story brief, editable narration, validation and approval gate."""
import os
from datetime import datetime

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFileDialog, QFrame, QHBoxLayout,
    QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMenu, QMessageBox, QPushButton, QSplitter,
    QTableWidget, QTableWidgetItem, QTextEdit, QToolButton, QVBoxLayout,
    QWidget,
)

from core.ai.script_validation import blocking_issues, estimated_read_seconds, validate_script, words_in
from core.project import Audio, Segment, Visual
from core.script_import import apply_script, auto_assign, parse_script
from core.subtitles import write_srt
from ui.theme.tokens import TOKENS


def fmt_time(seconds):
    seconds = max(0, int(round(seconds or 0)))
    return f"{seconds // 60}:{seconds % 60:02d}"


class ScriptStudioView(QWidget):
    analyzeRequested = Signal()
    outlineRequested = Signal()
    scriptRequested = Signal()
    rewriteRequested = Signal(list, str)
    importScriptRequested = Signal()
    saveRequested = Signal()
    exportRequested = Signal()
    storyBibleRequested = Signal()
    sceneFactsRequested = Signal()
    criticRequested = Signal()
    approved = Signal()

    def __init__(self, project, theme="dark", parent=None):
        super().__init__(parent)
        self.project = project
        self.theme_name = theme
        self._building = False
        self._undo_stack = []
        self._redo_stack = []
        self._versions = list(self.project.settings.get("script_versions", []))
        self._build()
        self.update_theme(theme)
        self.refresh()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        metrics = QHBoxLayout()
        metrics.setSpacing(10)
        self.metric_segments = self._metric("SEGMENTS", "0")
        self.metric_words = self._metric("WORDS", "0")
        self.metric_runtime = self._metric("EST. RUNTIME", "0:00")
        self.metric_issues = self._metric("CHECKS", "0")
        for card in (self.metric_segments, self.metric_words, self.metric_runtime, self.metric_issues):
            metrics.addWidget(card, 1)
        root.addLayout(metrics)

        menu_row = QHBoxLayout()
        menu_row.setSpacing(6)
        self.menu_file = self._menu_button("File", menu_row)
        self._menu_action(self.menu_file.menu(), "Import script…",
                          lambda: self.importScriptRequested.emit())
        self._menu_action(self.menu_file.menu(), "Save edits", self.save)
        self._menu_action(self.menu_file.menu(), "Export review data",
                          lambda: self.exportRequested.emit())
        self._menu_action(self.menu_file.menu(), "Export SRT…", self.export_srt)
        self._menu_action(self.menu_file.menu(), "Import SRT…", self.import_srt)
        self._menu_action(self.menu_file.menu(), "Version history…", self.show_history)
        self.menu_generate = self._menu_button("Generate", menu_row)
        self._menu_action(self.menu_generate.menu(), "Analyze source",
                          lambda: self.analyzeRequested.emit())
        self._menu_action(self.menu_generate.menu(), "Story brief",
                          lambda: self.outlineRequested.emit())
        self._menu_action(self.menu_generate.menu(), "Write narration",
                          lambda: self.scriptRequested.emit())
        self._menu_action(self.menu_generate.menu(), "Rewrite selected",
                          self.rewrite_selected)
        self._menu_action(self.menu_generate.menu(), "Edit story bible…",
                          lambda: self.storyBibleRequested.emit())
        self._menu_action(self.menu_generate.menu(), "Extract scene facts",
                          lambda: self.sceneFactsRequested.emit())
        self.menu_edit = self._menu_button("Edit", menu_row)
        self._menu_action(self.menu_edit.menu(), "Undo narration edit", self.undo)
        self._menu_action(self.menu_edit.menu(), "Redo narration edit", self.redo)
        self._menu_action(self.menu_edit.menu(), "Fit selected to timing", self.fit_selected)
        self._menu_action(self.menu_edit.menu(), "Split selected segment",
                          self.split_selected)
        self._menu_action(self.menu_edit.menu(), "Merge with next",
                          self.merge_selected)
        self._menu_action(self.menu_edit.menu(), "Select all",
                          self.table_select_all)
        self._menu_action(self.menu_edit.menu(), "Delete selected",
                          self.delete_selected)
        self.menu_review = self._menu_button("Review", menu_row)
        self._menu_action(self.menu_review.menu(), "Recheck script", self.refresh)
        self._menu_action(self.menu_review.menu(), "Critique script",
                          lambda: self.criticRequested.emit())
        self._menu_action(self.menu_review.menu(), "Approve script", self.approve)
        menu_row.addStretch()
        self.script_mode = QLabel("PROFESSIONAL SCRIPT")
        self.script_mode.setObjectName("scriptMode")
        menu_row.addWidget(self.script_mode)
        root.addLayout(menu_row)

        filters = QHBoxLayout()
        filters.setSpacing(8)
        self.filter_input = QLineEdit()
        self.filter_input.setPlaceholderText("Search narration, beat or source…")
        self.filter_input.setClearButtonEnabled(True)
        self.filter_input.textChanged.connect(self._apply_filters)
        filters.addWidget(self.filter_input, 1)
        self.status_filter = QComboBox()
        self.status_filter.addItems(
            ["All statuses", "Empty", "Check", "Low conf", "Edited", "Ready"])
        self.status_filter.currentTextChanged.connect(self._apply_filters)
        filters.addWidget(self.status_filter)
        root.addLayout(filters)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.btn_analyze = QPushButton("Analyze source")
        self.btn_analyze.setObjectName("secondaryBtn")
        self.btn_analyze.clicked.connect(self.analyzeRequested.emit)
        actions.addWidget(self.btn_analyze)
        self.btn_outline = QPushButton("Story brief")
        self.btn_outline.setObjectName("secondaryBtn")
        self.btn_outline.clicked.connect(self.outlineRequested.emit)
        actions.addWidget(self.btn_outline)
        self.btn_script = QPushButton("Write narration")
        self.btn_script.setObjectName("primaryBtn")
        self.btn_script.clicked.connect(self.scriptRequested.emit)
        actions.addWidget(self.btn_script)
        actions.addStretch()
        self.btn_approve = QPushButton("Approve script")
        self.btn_approve.setObjectName("primaryBtn")
        self.btn_approve.clicked.connect(self.approve)
        actions.addWidget(self.btn_approve)
        root.addLayout(actions)

        actions2 = QHBoxLayout()
        actions2.setSpacing(8)
        actions2.addWidget(QLabel("Narration language"))
        self.language_combo = QComboBox()
        from core.audio.voice_catalog import LANGUAGE_CHOICES, language_name
        for label in LANGUAGE_CHOICES:
            if label != "All languages":
                self.language_combo.addItem(label)
        current = language_name(str(self.project.settings.get("language", "en")))
        index = self.language_combo.findText(current)
        if index >= 0:
            self.language_combo.setCurrentIndex(index)
        self.language_combo.currentTextChanged.connect(
            lambda label: self._set_language(label))
        actions2.addWidget(self.language_combo)
        self.btn_import = QPushButton("Import script")
        self.btn_import.setObjectName("ghostBtn")
        self.btn_import.clicked.connect(self.importScriptRequested.emit)
        actions2.addWidget(self.btn_import)
        self.btn_save = QPushButton("Save edits")
        self.btn_save.setObjectName("ghostBtn")
        self.btn_save.clicked.connect(self.save)
        actions2.addWidget(self.btn_save)
        self.btn_rewrite = QPushButton("Rewrite selected")
        self.btn_rewrite.setObjectName("secondaryBtn")
        self.btn_rewrite.clicked.connect(self.rewrite_selected)
        actions2.addWidget(self.btn_rewrite)
        actions2.addStretch()
        root.addLayout(actions2)

        self.engine_lbl = QLabel("")
        self.engine_lbl.setObjectName("fieldHint")
        self.engine_lbl.setWordWrap(True)
        root.addWidget(self.engine_lbl)

        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.setChildrenCollapsible(False)

        table_host = QWidget()
        th = QVBoxLayout(table_host)
        th.setContentsMargins(0, 0, 0, 0)
        th.setSpacing(8)
        self.table = QTableWidget()
        self.table.setColumnCount(7)
        self.table.setHorizontalHeaderLabels(
            ["#", "Source", "Visual beat", "Narration", "Words", "Read", "Status"])
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setWordWrap(True)
        self.table.setEditTriggers(
            QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed
            | QAbstractItemView.SelectedClicked)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Interactive)
        self.table.setColumnWidth(1, 120)
        header.setSectionResizeMode(2, QHeaderView.Interactive)
        self.table.setColumnWidth(2, 180)
        header.setSectionResizeMode(3, QHeaderView.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(6, QHeaderView.ResizeToContents)
        self.table.verticalHeader().setDefaultSectionSize(68)
        self.table.setStyleSheet("QTableWidget { font-size: 12px; }")
        self.table.itemChanged.connect(self._item_changed)
        self.table.installEventFilter(self)
        th.addWidget(self.table, 1)

        row_actions = QHBoxLayout()
        row_actions.setSpacing(8)
        self.btn_split = QPushButton("Split segment")
        self.btn_split.setObjectName("ghostBtn")
        self.btn_split.clicked.connect(self.split_selected)
        self.btn_merge = QPushButton("Merge next")
        self.btn_merge.setObjectName("ghostBtn")
        self.btn_merge.clicked.connect(self.merge_selected)
        self.btn_select_all = QPushButton("Select all")
        self.btn_select_all.setObjectName("ghostBtn")
        self.btn_select_all.clicked.connect(self.table.selectAll)
        self.btn_delete = QPushButton("Delete selected")
        self.btn_delete.setObjectName("dangerBtn")
        self.btn_delete.clicked.connect(self.delete_selected)
        row_actions.addWidget(self.btn_split)
        row_actions.addWidget(self.btn_merge)
        row_actions.addWidget(self.btn_select_all)
        row_actions.addWidget(self.btn_delete)
        row_actions.addStretch()
        th.addLayout(row_actions)
        self.hint = QLabel(
            "Double-click narration to edit. Changes invalidate generated voice.")
        self.hint.setObjectName("fieldHint")
        self.hint.setWordWrap(True)
        th.addWidget(self.hint)
        self.splitter.addWidget(table_host)

        side = QFrame()
        side.setObjectName("panelCard")
        side.setMinimumWidth(320)
        side.setMaximumWidth(380)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(14, 12, 14, 12)
        sl.setSpacing(8)
        brief_title = QLabel("Story brief")
        brief_title.setObjectName("sectionTitle")
        sl.addWidget(brief_title)
        self.brief = QTextEdit()
        self.brief.setReadOnly(True)
        self.brief.setFixedHeight(168)
        self.brief.setPlaceholderText(
            "Analyze the source, then generate a story brief before writing narration.")
        sl.addWidget(self.brief)
        checks_title = QLabel("Script checks")
        checks_title.setObjectName("sectionTitle")
        sl.addWidget(checks_title)
        self.issues = QListWidget()
        self.issues.setAlternatingRowColors(False)
        self.issues.setWordWrap(True)
        self.issues.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.issues.setTextElideMode(Qt.ElideNone)
        sl.addWidget(self.issues, 1)
        self.btn_export = QPushButton("Export review data")
        self.btn_export.setObjectName("ghostBtn")
        self.btn_export.setToolTip(
            "Export structured analysis and corrections as JSONL training data")
        self.btn_export.clicked.connect(self.exportRequested)
        sl.addWidget(self.btn_export)
        self.splitter.addWidget(side)
        self.splitter.setSizes([820, 300])
        root.addWidget(self.splitter, 1)

    def _menu_button(self, title, layout):
        button = QToolButton()
        button.setText(title)
        button.setPopupMode(QToolButton.InstantPopup)
        button.setMenu(QMenu(button))
        button.setCursor(Qt.PointingHandCursor)
        button.setObjectName("scriptMenuButton")
        layout.addWidget(button)
        return button

    @staticmethod
    def _menu_action(menu, text, callback):
        action = menu.addAction(text)
        action.triggered.connect(callback)
        return action

    def table_select_all(self):
        self.table.selectAll()

    def _metric(self, title, value):
        card = QFrame()
        card.setObjectName("scriptMetric")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(2)
        label = QLabel(title)
        label.setObjectName("metricLabel")
        layout.addWidget(label)
        number = QLabel(value)
        number.setObjectName("metricValue")
        layout.addWidget(number)
        card.value_label = number
        return card

    # ------------------------------------------------------------------ data
    def _set_language(self, label):
        from core.audio.voice_catalog import language_code
        self.project.settings["language"] = language_code(label)
        self.project.settings["script_approved"] = False
        self.saveRequested.emit()
        self.statusBarMessage(
            f"Narration language set to {label}. Write narration again.")

    def set_project(self, project):
        self.project = project
        self.refresh()

    def refresh(self):
        self._building = True
        segments = list(self.project.segments)
        self.table.setRowCount(len(segments))
        for row, seg in enumerate(segments):
            id_item = QTableWidgetItem(str(seg.id))
            id_item.setData(Qt.UserRole, seg.id)
            id_item.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
            self.table.setItem(row, 0, id_item)

            source_name = seg.source_label or os.path.basename(seg.visual.file or "Source")
            source_item = QTableWidgetItem(
                f"{source_name}\n{fmt_time(seg.visual.start)}–{fmt_time(seg.visual.end)}")
            source_item.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
            source_item.setToolTip(seg.visual.file or "")
            self.table.setItem(row, 1, source_item)

            beat = QTableWidgetItem(seg.analysis or "Not analyzed")
            beat.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
            confidence = (f"\n\nConfidence: {seg.analysis_confidence:.0%}"
                          if seg.analysis_confidence is not None else "")
            beat.setToolTip((seg.analysis or "Analyze the source to fill this beat.") + confidence)
            self.table.setItem(row, 2, beat)

            narr = QTableWidgetItem(seg.narration or "")
            narr.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled | Qt.ItemIsEditable)
            narr.setToolTip("Double-click to edit narration.")
            self.table.setItem(row, 3, narr)

            words = QTableWidgetItem("")
            words.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
            self.table.setItem(row, 4, words)
            read = QTableWidgetItem("")
            read.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
            self.table.setItem(row, 5, read)
            status = QTableWidgetItem("")
            status.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
            self.table.setItem(row, 6, status)
            self._paint_row(row, seg, narr.text())
        self._building = False
        self.brief.setPlainText(
            self.project.settings.get("story_outline")
            or "No story brief yet. Use Story brief after analyzing the source.")
        self._update_summary()
        self._refresh_issues()
        self._update_actions()
        self._update_engine_label()
        self._apply_filters()

    def _update_engine_label(self):
        provider = str(self.project.settings.get("llm", "anthropic")).lower()
        model = self.project.settings.get("model")
        if provider == "anthropic":
            vision = f"{model or 'claude-sonnet-5-5'} (Anthropic)"
        elif provider == "openai":
            vision = f"{model or 'gpt-4o'} (OpenAI)"
        elif provider == "openrouter":
            vision = f"{model or 'openrouter/auto'} (OpenRouter)"
        elif provider in ("omniroute", "openai-compatible", "openai_compatible"):
            vision = f"{model or 'auto/vision'} (OmniRoute)"
        elif provider == "ollama":
            vision = f"{model or 'qwen2.5vl:7b'} (Ollama)"
        elif provider == "native":
            vision = "Native offline director (no key)"
        elif provider == "mock":
            vision = "Mock provider (test only)"
        else:
            vision = provider.title()
        if self.project.source_type == "comic":
            panel_backend = str(self.project.settings.get("panel_backend", "opencv")).lower()
            detector = ("Comic panels · OpenCV gutter detection"
                        if panel_backend in ("", "opencv", "gutter")
                        else f"Comic panels · {panel_backend.upper()} backend")
        else:
            shot_backend = str(self.project.settings.get("shot_backend", "pyscenedetect")).lower()
            shot = "PySceneDetect" if shot_backend in ("", "pyscenedetect", "scene") else "TransNetV2"
            frames = int(self.project.settings.get("analysis_frames", 3))
            detector = f"Video shots · {shot} · {frames}-frame sampling"
        self.engine_lbl.setText(f"Analysis engine: {vision}   ·   {detector}")

    def _paint_row(self, row, seg, narration):
        words = words_in(narration)
        budget = max(1, int(seg.word_budget or 1))
        duration = max(0.0, seg.visual.end - seg.visual.start)
        read = estimated_read_seconds(words)
        self.table.item(row, 4).setText(f"{words}/{budget}")
        self.table.item(row, 5).setText(f"{read:.1f}s")
        t = TOKENS.get(self.theme_name, TOKENS["dark"])
        warning = QColor(t["warning"])
        danger = QColor(t["danger"])
        ok = QColor(t["success"])
        self.table.item(row, 4).setForeground(warning if words > budget * 1.2 else ok)
        self.table.item(row, 5).setForeground(warning if duration and read > duration * 1.15 else ok)
        status, color = self._status_for(seg, narration)
        self.table.item(row, 6).setText(status)
        self.table.item(row, 6).setForeground(color)

    def _status_for(self, seg, narration):
        t = TOKENS.get(self.theme_name, TOKENS["dark"])
        words = words_in(narration)
        budget = max(1, int(seg.word_budget or 1))
        duration = max(0.0, seg.visual.end - seg.visual.start)
        read = estimated_read_seconds(words)
        if not narration.strip():
            return "Empty", QColor(t["danger"])
        if words > budget * 1.2 or (duration and read > duration * 1.15):
            return "Check", QColor(t["warning"])
        if seg.analysis_confidence is not None and seg.analysis_confidence < 0.4:
            return "Low conf", QColor(t["warning"])
        if seg.user_edited:
            return "Edited", QColor(t["accent"])
        return "Ready", QColor(t["success"])

    def _item_changed(self, item):
        if self._building or item.column() != 3:
            return
        row = item.row()
        seg = self._segment_for_row(row)
        if not seg:
            return
        old = seg.narration
        if item.text() == old:
            return
        self._undo_stack.append((seg.id, old, item.text()))
        self._undo_stack = self._undo_stack[-100:]
        self._redo_stack.clear()
        seg.narration = item.text()
        seg.user_edited = True
        self.project.settings["script_approved"] = False
        if seg.audio.file:
            seg.audio = Audio()
        self._building = True
        self._paint_row(row, seg, item.text())
        self._building = False
        self._update_summary()
        self._refresh_issues()
        self._apply_filters()

    def _segment_for_row(self, row):
        item = self.table.item(row, 0)
        if item is None:
            return None
        seg_id = item.data(Qt.UserRole)
        return next((seg for seg in self.project.segments if seg.id == seg_id), None)

    def _update_summary(self):
        segments = self.project.segments
        total_words = sum(words_in(seg.narration) for seg in segments)
        self.metric_segments.value_label.setText(str(len(segments)))
        self.metric_words.value_label.setText(f"{total_words:,}")
        self.metric_runtime.value_label.setText(fmt_time(estimated_read_seconds(total_words)))

    def _refresh_issues(self):
        self.issues.clear()
        issues = validate_script(self.project)
        if not issues:
            item = QListWidgetItem("All checks passed. Ready for voice.")
            item.setForeground(QColor(TOKENS.get(self.theme_name, TOKENS["dark"])["success"]))
            self.issues.addItem(item)
        else:
            t = TOKENS.get(self.theme_name, TOKENS["dark"])
            for issue in issues:
                item = QListWidgetItem(f"{'Error' if issue.severity == 'error' else 'Check'} · {issue.message}")
                item.setForeground(QColor(t["danger"] if issue.severity == "error" else t["warning"]))
                item.setToolTip(issue.message)
                self.issues.addItem(item)
        critique = self.project.settings.get("script_critique") or {}
        for issue in critique.get("issues", [])[:10]:
            item = QListWidgetItem(
                f"Critic · segment {issue.get('segment', '?')} · {issue.get('issue', '')}")
            item.setForeground(QColor(
                TOKENS.get(self.theme_name, TOKENS["dark"])[
                    "danger" if issue.get("severity") == "error" else "warning"]))
            item.setToolTip(issue.get("fix", ""))
            self.issues.addItem(item)
        errors = len(blocking_issues(issues))
        checks = len(issues) + len(critique.get("issues", []))
        if errors:
            label = f"{errors} blocking"
        elif checks:
            label = f"{checks} check" + ("" if checks == 1 else "s")
        else:
            label = "All checks clear"
        self.metric_issues.value_label.setText(label)
        self.metric_issues.value_label.setStyleSheet(
            f"color: {TOKENS.get(self.theme_name, TOKENS['dark'])['danger' if errors else 'success']};")

    def _update_actions(self):
        has_segments = bool(self.project.segments)
        has_sources = bool(self.project.source_files)
        self.btn_analyze.setEnabled(has_sources)
        self.btn_analyze.setText("Ingest & analyze source" if not has_segments else "Analyze source")
        self.btn_analyze.setObjectName("primaryBtn" if not has_segments else "secondaryBtn")
        self.btn_script.setObjectName("secondaryBtn" if not has_segments else "primaryBtn")
        for button in (self.btn_analyze, self.btn_script):
            button.style().unpolish(button)
            button.style().polish(button)
        self.btn_outline.setEnabled(has_segments)
        self.btn_script.setEnabled(has_segments)
        self.btn_import.setEnabled(has_segments)
        self.btn_rewrite.setEnabled(has_segments)
        self.btn_approve.setEnabled(has_segments)
        self.menu_file.setEnabled(has_segments)
        self.menu_generate.setEnabled(has_sources or has_segments)
        self.menu_edit.setEnabled(has_segments)
        self.menu_review.setEnabled(has_segments)
        self.btn_split.setEnabled(has_segments)
        self.btn_merge.setEnabled(has_segments)
        self.btn_select_all.setEnabled(has_segments)
        self.btn_delete.setEnabled(has_segments)
        self.btn_export.setEnabled(has_segments)
        if not has_segments:
            self.hint.setText("No segments yet. Import sources, then click Ingest & analyze source.")
        else:
            self.hint.setText(
                "Double-click narration to edit · drag rows to select · Delete removes selected.")

    def _selected_rows(self):
        return sorted({index.row() for index in self.table.selectedIndexes()})

    def _apply_filters(self, *_args):
        if not hasattr(self, "filter_input"):
            return
        query = self.filter_input.text().strip().lower()
        status_filter = self.status_filter.currentText()
        for row in range(self.table.rowCount()):
            seg = self._segment_for_row(row)
            if seg is None:
                self.table.setRowHidden(row, True)
                continue
            narration = self.table.item(row, 3).text()
            haystack = " ".join([
                str(seg.id), seg.source_label or "", seg.analysis or "",
                narration, os.path.basename(seg.visual.file or ""),
            ]).lower()
            status, _ = self._status_for(seg, narration)
            visible = query in haystack
            if status_filter != "All statuses" and status != status_filter:
                visible = False
            self.table.setRowHidden(row, not visible)

    def undo(self):
        if not self._undo_stack:
            return
        seg_id, old, _new = self._undo_stack.pop()
        seg = next((item for item in self.project.segments if item.id == seg_id), None)
        if seg is None:
            return
        self._redo_stack.append((seg_id, old, seg.narration))
        seg.narration = old
        seg.user_edited = True
        seg.audio = Audio()
        self.project.settings["script_approved"] = False
        self._refresh_after_history(seg_id)

    def redo(self):
        if not self._redo_stack:
            return
        seg_id, _old, new = self._redo_stack.pop()
        seg = next((item for item in self.project.segments if item.id == seg_id), None)
        if seg is None:
            return
        self._undo_stack.append((seg_id, seg.narration, new))
        seg.narration = new
        seg.user_edited = True
        seg.audio = Audio()
        self.project.settings["script_approved"] = False
        self._refresh_after_history(seg_id)

    def _refresh_after_history(self, seg_id):
        self.saveRequested.emit()
        self.refresh()
        for row in range(self.table.rowCount()):
            if self._segment_for_row(row) and self._segment_for_row(row).id == seg_id:
                self.table.selectRow(row)
                break

    def fit_selected(self):
        rows = self._selected_rows()
        if not rows:
            QMessageBox.information(self, "Fit to timing", "Select one or more segments first.")
            return
        changed = 0
        for row in rows:
            seg = self._segment_for_row(row)
            if seg is None:
                continue
            words = (seg.narration or "").split()
            budget = max(1, int(seg.word_budget or 0))
            if budget <= 0:
                budget = max(1, int(max(0.0, seg.visual.end - seg.visual.start) * 2.5))
            if len(words) <= budget:
                continue
            seg.narration = " ".join(words[:budget]).rstrip(" ,.;:") + "…"
            seg.user_edited = True
            seg.audio = Audio()
            self._building = True
            item = self.table.item(row, 3)
            if item is not None:
                item.setText(seg.narration)
            self._building = False
            self._paint_row(row, seg, seg.narration)
            changed += 1
        if not changed:
            QMessageBox.information(self, "Fit to timing", "Selected narration already fits.")
            return
        self.project.settings["script_approved"] = False
        self.save()
        self.refresh()

    def export_srt(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Export SRT", "narration.srt", "SubRip (*.srt);;All files (*)")
        if not path:
            return
        try:
            count = write_srt(self.project, path)
            self.statusBarMessage(f"Exported {count} subtitle cue(s).")
        except Exception as exc:
            QMessageBox.critical(self, "SRT export failed", str(exc))

    def import_srt(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Import SRT", "", "SubRip (*.srt);;All files (*)")
        if not path:
            return
        try:
            blocks = parse_script(path)
            assignments = auto_assign(blocks, self.project.segments)
            applied = apply_script(self.project, blocks, assignments)
        except Exception as exc:
            QMessageBox.critical(self, "SRT import failed", str(exc))
            return
        self.saveRequested.emit()
        self.refresh()
        self.statusBarMessage(f"Imported SRT into {applied} segment(s).")

    def statusBarMessage(self, message):
        self.find_parent_statusbar = getattr(self, "find_parent_statusbar", None)
        parent = self.parent()
        if parent is not None and hasattr(parent, "statusbar"):
            parent.statusbar.showMessage(message)

    def _snapshot(self):
        return {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "narration": {str(seg.id): seg.narration for seg in self.project.segments},
        }

    def show_history(self):
        versions = list(self.project.settings.get("script_versions", []))
        if not versions:
            QMessageBox.information(self, "Script history", "No saved script versions yet.")
            return
        labels = [f"{item.get('timestamp', 'Unknown')} · {len(item.get('narration', {}))} segments"
                  for item in reversed(versions)]
        choice, ok = QInputDialog.getItem(
            self, "Script history", "Restore a saved version:", labels, 0, False)
        if not ok:
            return
        index = len(versions) - 1 - labels.index(choice)
        stored = versions[index].get("narration", {})
        for seg in self.project.segments:
            if str(seg.id) in stored:
                seg.narration = stored[str(seg.id)]
                seg.user_edited = True
                seg.audio = Audio()
        self.project.settings["script_approved"] = False
        self.saveRequested.emit()
        self.refresh()

    # ------------------------------------------------------------------ actions
    def save(self):
        self._sync_table()
        versions = list(self.project.settings.get("script_versions", []))
        versions.append(self._snapshot())
        versions = versions[-25:]
        self.project.settings["script_versions"] = versions
        self.saveRequested.emit()
        self.refresh()
        self._update_actions()

    def rewrite_selected(self):
        rows = self._selected_rows()
        if not rows:
            QMessageBox.information(self, "Rewrite narration", "Select one or more segments first.")
            return
        ids = [self._segment_for_row(row).id for row in rows]
        feedback, ok = QInputDialog.getMultiLineText(
            self, "Rewrite selected narration",
            "Tell the AI what to change. Be specific about tone, clarity, length, or focus:",
            "Rewrite these as a clear, professional story explanation. "
            "Keep the same facts and timing.")
        if ok and feedback.strip():
            self.rewriteRequested.emit(ids, feedback.strip())

    def eventFilter(self, watched, event):
        if (watched is self.table and event.type() == QEvent.Type.KeyPress
                and event.key() in (Qt.Key_Delete, Qt.Key_Backspace)
                and self.table.state() != QAbstractItemView.EditingState):
            self.delete_selected()
            return True
        return super().eventFilter(watched, event)

    def _sync_table(self):
        for row in range(self.table.rowCount()):
            seg = self._segment_for_row(row)
            item = self.table.item(row, 3)
            if seg and item and item.text() != seg.narration:
                seg.narration = item.text()
                seg.user_edited = True
                seg.audio = Audio()
                self.project.settings["script_approved"] = False

    def approve(self):
        self._sync_table()
        issues = validate_script(self.project)
        blocked = blocking_issues(issues)
        if blocked:
            detail = "\n".join(f"- {issue.message}" for issue in blocked[:5])
            QMessageBox.warning(
                self, "Script needs attention",
                "Fix these blocking issues before voice generation:\n\n" + detail)
            return
        if issues:
            choice = QMessageBox.question(
                self, "Approve with warnings?",
                f"{len(issues)} timing/quality warnings remain.\n\nApprove this script anyway?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if choice != QMessageBox.Yes:
                return
        self.project.settings["script_approved"] = True
        self.saveRequested.emit()
        self.approved.emit()
        self.refresh()

    def split_selected(self):
        rows = self._selected_rows()
        if not rows:
            QMessageBox.information(self, "Split segment", "Select a segment first.")
            return
        row = rows[0]
        seg = self._segment_for_row(row)
        text = seg.narration.strip() if seg else ""
        words = text.split()
        if len(words) < 2:
            QMessageBox.information(self, "Split segment", "This segment needs at least two words to split.")
            return
        mid = len(words) // 2
        first, second = " ".join(words[:mid]), " ".join(words[mid:])
        midpoint = (seg.visual.start + seg.visual.end) / 2
        new = Segment(
            id=max((s.id for s in self.project.segments), default=0) + 1,
            visual=Visual(type=seg.visual.type, file=seg.visual.file,
                          start=midpoint, end=seg.visual.end, crop=seg.visual.crop),
            dialogue=[], analysis=seg.analysis, narration=second,
            word_budget=max(1, seg.word_budget // 2), audio=Audio(), user_edited=True)
        seg.visual.end = midpoint
        seg.narration = first
        seg.word_budget = max(1, seg.word_budget // 2)
        seg.audio = Audio()
        seg.user_edited = True
        self.project.settings["script_approved"] = False
        self.project.segments.insert(self.project.segments.index(seg) + 1, new)
        self.saveRequested.emit()
        self.refresh()
        self.table.selectRow(row + 1)

    def merge_selected(self):
        rows = self._selected_rows()
        if not rows:
            QMessageBox.information(self, "Merge segments", "Select a segment first.")
            return
        row = rows[0]
        if row + 1 >= self.table.rowCount():
            QMessageBox.information(self, "Merge segments", "There is no next segment to merge.")
            return
        first = self._segment_for_row(row)
        second = self._segment_for_row(row + 1)
        first.narration = " ".join(filter(None, [first.narration.strip(), second.narration.strip()]))
        first.analysis = " ".join(filter(None, [first.analysis.strip(), second.analysis.strip()]))
        first.dialogue.extend(second.dialogue)
        first.visual.end = second.visual.end
        first.word_budget = max(1, first.word_budget + second.word_budget)
        first.audio = Audio()
        first.user_edited = True
        self.project.settings["script_approved"] = False
        self.project.segments.remove(second)
        self.saveRequested.emit()
        self.refresh()
        self.table.selectRow(max(0, row - 1) if row >= self.table.rowCount() else row)

    def delete_selected(self):
        rows = self._selected_rows()
        if not rows:
            QMessageBox.information(self, "Delete segments", "Select at least one segment.")
            return
        ids = {self._segment_for_row(row).id for row in rows}
        if QMessageBox.question(
                self, "Delete segments",
                f"Delete {len(ids)} selected segment(s)?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        self.project.segments = [seg for seg in self.project.segments if seg.id not in ids]
        self.project.settings["script_approved"] = False
        self.saveRequested.emit()
        self.refresh()

    # ------------------------------------------------------------------ theme
    def update_theme(self, theme):
        self.theme_name = theme
        t = TOKENS.get(theme, TOKENS["dark"])
        self.setStyleSheet(f"""
            QFrame#scriptMetric {{
                background: {t["card"]}; border: 1px solid {t["border"]};
                border-radius: 9px;
            }}
            QLabel#metricLabel {{
                color: {t["muted"]}; font-size: 9px; font-weight: 700;
                letter-spacing: 1px; background: transparent;
            }}
            QLabel#metricValue {{
                color: {t["text"]}; font-size: 18px; font-weight: 700;
                background: transparent;
            }}
            QToolButton#scriptMenuButton {{
                background: {t["card"]}; color: {t["text"]};
                border: 1px solid {t["border"]}; border-radius: 6px;
                padding: 5px 12px; font-weight: 600;
            }}
            QToolButton#scriptMenuButton:hover {{
                border-color: {t["accent"]}; color: {t["accent"]};
            }}
            QToolButton#scriptMenuButton::menu-indicator {{
                subcontrol-position: right center; right: 6px;
            }}
            QLabel#scriptMode {{
                color: {t["muted"]}; font-size: 9px; font-weight: 700;
                letter-spacing: 1px; padding-right: 4px;
            }}
            QTableWidget {{
                background: {t["panel"]}; alternate-background-color: {t["card"]};
                border: 1px solid {t["border"]}; border-radius: 8px;
                gridline-color: {t["border"]};
                selection-background-color: {t["card_hover"]};
                selection-color: {t["text"]};
                font-size: 12px;
            }}
            QTableWidget::item {{ padding: 6px; }}
            QHeaderView::section {{
                background: {t["card"]}; color: {t["muted"]};
                border: none; border-bottom: 1px solid {t["border"]};
                padding: 7px; font-size: 11px; font-weight: 700;
            }}
            QTextEdit {{
                background: {t["card"]}; color: {t["text"]};
                border: 1px solid {t["border"]}; border-radius: 7px;
                padding: 8px; font-size: 12px;
            }}
            QListWidget {{
                background: {t["card"]}; color: {t["text"]};
                border: 1px solid {t["border"]}; border-radius: 7px;
                padding: 4px; font-size: 10px;
            }}
            QListWidget::item {{ padding: 4px; }}
        """)
        self._refresh_issues()
        for row in range(self.table.rowCount()):
            seg = self._segment_for_row(row)
            item = self.table.item(row, 3)
            if seg and item:
                self._paint_row(row, seg, item.text())
