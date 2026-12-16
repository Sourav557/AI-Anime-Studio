"""Editor project bar: brand, project identity, search, theme and mode controls."""
import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, QLabel, QLineEdit,
                               QPushButton, QComboBox, QFrame)
from PySide6.QtGui import QPixmap

from ui.theme.icons import icon
from ui.theme.design_system import CONTROLS, PALETTE, SPACING
from ui.theme.tokens import TOKENS

_LOGO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "logo.png")


class TopBar(QWidget):
    modeChanged = Signal(str)
    projectNameChanged = Signal(str)
    homeClicked = Signal()
    searchRequested = Signal()
    themeToggled = Signal()
    pipelineToggled = Signal()
    activityToggled = Signal()
    agentRequested = Signal()
    exportRequested = Signal()
    workflowChanged = Signal(int)  # stack index

    def __init__(self, project_name: str, theme="dark", parent=None):
        super().__init__(parent)
        self.setObjectName("topBar")
        self.setFixedHeight(64)
        self.theme_name = theme

        layout = QHBoxLayout(self)
        layout.setContentsMargins(SPACING.md + 4, 0, SPACING.md + 4, 0)
        layout.setSpacing(SPACING.sm)

        self.logo = QLabel()
        self.logo.setFixedSize(28, 28)
        self.logo.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.logo)

        brand = QVBoxLayout()
        brand.setSpacing(0)
        self.brand_name = QLabel("Anime AI Studio")
        self.brand_name.setObjectName("brandName")
        self.brand_sub = QLabel("AI RECAP WORKSPACE")
        self.brand_sub.setObjectName("brandSub")
        brand.addWidget(self.brand_name)
        brand.addWidget(self.brand_sub)
        layout.addLayout(brand)

        self.btn_home = QPushButton()
        self.btn_home.setObjectName("iconBtn")
        self.btn_home.setFixedSize(30, 30)
        self.btn_home.setCursor(Qt.PointingHandCursor)
        self.btn_home.setToolTip("Back to Launcher")
        self.btn_home.clicked.connect(self.homeClicked)
        layout.addWidget(self.btn_home)

        line = QFrame()
        line.setFrameShape(QFrame.VLine)
        line.setObjectName("barDivider")
        layout.addWidget(line)

        project = QVBoxLayout()
        project.setSpacing(1)
        project.addWidget(self._tiny("PROJECT"))
        self.name_edit = QLineEdit(
            "Untitled project" if project_name in ("", "unnamed")
            else project_name)
        self.name_edit.setFixedWidth(280)
        self.name_edit.setFixedHeight(CONTROLS.standard)
        self.name_edit.setStyleSheet(
            f"QLineEdit {{ background: {PALETTE.bg_input};"
            f" border: 1px solid {PALETTE.border};"
            f" border-radius: {CONTROLS.radius_sm}px;"
            f" color: {PALETTE.text}; font-size: 13px;"
            " font-weight: 600; padding: 1px 8px; }")
        self.name_edit.setAlignment(Qt.AlignLeft)
        self.name_edit.setPlaceholderText("Untitled project")
        self.name_edit.editingFinished.connect(
            lambda: self.projectNameChanged.emit(self.name_edit.text().strip()))
        project.addWidget(self.name_edit)
        layout.addLayout(project)

        self.status_lbl = QLabel("Saved")
        self.status_lbl.setObjectName("saveStatus")
        layout.addWidget(self.status_lbl)
        layout.addStretch()

        # Premiere-style workspace tabs: the recap workflow, always visible.
        self.workflow_btns = {}
        for label, index in (("Media", 0), ("Script", 1), ("Voice", 7),
                             ("Assemble", 8), ("Captions", 8), ("Export", 4)):
            btn = QPushButton(label)
            btn.setObjectName("workflowTab")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setToolTip(f"Go to {label}")
            btn.clicked.connect(
                lambda _checked=False, i=index, b=btn:
                self._on_workflow_clicked(i, b))
            self.workflow_btns.setdefault(index, []).append(btn)
            layout.addWidget(btn)
        layout.addStretch()

        self.btn_search = QPushButton("  Search commands")
        self.btn_search.setObjectName("searchBtn")
        self.btn_search.setFixedHeight(CONTROLS.standard)
        self.btn_search.setMinimumWidth(240)
        self.btn_search.setCursor(Qt.PointingHandCursor)
        self.btn_search.setToolTip("Search commands (Ctrl+K)")
        self.btn_search.clicked.connect(self.searchRequested)
        layout.addWidget(self.btn_search)

        self.btn_theme = QPushButton()
        self.btn_theme.setObjectName("iconBtn")
        self.btn_theme.setFixedSize(32, 32)
        self.btn_theme.setCursor(Qt.PointingHandCursor)
        self.btn_theme.setToolTip("Toggle light / dark theme")
        self.btn_theme.clicked.connect(self.themeToggled)
        layout.addWidget(self.btn_theme)

        self.btn_pipeline = QPushButton()
        self.btn_pipeline.setObjectName("iconBtn")
        self.btn_pipeline.setFixedSize(32, 32)
        self.btn_pipeline.setCheckable(True)
        self.btn_pipeline.setChecked(True)
        self.btn_pipeline.setCursor(Qt.PointingHandCursor)
        self.btn_pipeline.setToolTip("Show / hide pipeline panel")
        self.btn_pipeline.clicked.connect(self.pipelineToggled)
        layout.addWidget(self.btn_pipeline)

        self.btn_activity = QPushButton()
        self.btn_activity.setObjectName("iconBtn")
        self.btn_activity.setFixedSize(32, 32)
        self.btn_activity.setCheckable(True)
        self.btn_activity.setChecked(True)
        self.btn_activity.setCursor(Qt.PointingHandCursor)
        self.btn_activity.setToolTip("Show / hide activity panel")
        self.btn_activity.clicked.connect(self.activityToggled)
        layout.addWidget(self.btn_activity)

        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["Guided", "Pro", "Auto"])
        self.mode_combo.setCurrentText("Pro")
        self.mode_combo.setMinimumWidth(118)
        self.mode_combo.currentTextChanged.connect(self.modeChanged)
        layout.addWidget(self.mode_combo)

        self.btn_agent_top = QPushButton("Agent")
        self.btn_agent_top.setObjectName("topAgentBtn")
        self.btn_agent_top.setCursor(Qt.PointingHandCursor)
        self.btn_agent_top.setToolTip("Recap Copilot")
        self.btn_agent_top.clicked.connect(self.agentRequested)
        self.btn_agent_top.hide()
        layout.addWidget(self.btn_agent_top)

        self.btn_export_top = QPushButton("Export")
        self.btn_export_top.setObjectName("topExportBtn")
        self.btn_export_top.setCursor(Qt.PointingHandCursor)
        self.btn_export_top.setToolTip("Export the current timeline")
        self.btn_export_top.clicked.connect(self.exportRequested)
        self.btn_export_top.hide()
        layout.addWidget(self.btn_export_top)

        self.update_theme(theme)

    @staticmethod
    def _tiny(text):
        label = QLabel(text)
        label.setObjectName("tinyLabel")
        return label

    def set_compact(self, compact: bool) -> None:
        """Compact editor chrome: drop branding, shrink search and height."""
        self.setFixedHeight(52 if compact else 64)
        for widget in (getattr(self, "logo", None),
                       getattr(self, "brand_name", None),
                       getattr(self, "brand_sub", None),
                       getattr(self, "btn_home", None)):
            if widget is not None:
                widget.setVisible(not compact)
        self.name_edit.setFixedWidth(220 if compact else 280)
        self.btn_search.setMinimumWidth(170 if compact else 240)
        self.btn_search.setText("  Search" if compact else "  Search commands")
        self.mode_combo.setMinimumWidth(90 if compact else 118)

    def _on_workflow_clicked(self, index, btn):
        self.set_workflow(index, active=btn)
        self.workflowChanged.emit(index)

    def set_workflow(self, index, active=None):
        for idx, btns in getattr(self, "workflow_btns", {}).items():
            for n, b in enumerate(btns):
                b.setChecked(b is active if active is not None
                             else idx == index and n == 0)

    def set_project_name(self, name: str):
        display = "Untitled project" if name in ("", "unnamed") else name
        if self.name_edit.text() != display:
            self.name_edit.setText(display)

    def set_status(self, text: str):
        self.status_lbl.setText(text)

    def _alive(self):
        try:
            from shiboken6 import isValid
            return isValid(self) and isValid(self.btn_activity)
        except Exception:
            return True

    def set_activity_checked(self, checked: bool):
        if not self._alive():
            return
        self.btn_activity.setChecked(checked)

    def set_pipeline_checked(self, checked: bool):
        self.btn_pipeline.setChecked(checked)

    def update_theme(self, theme: str):
        self.theme_name = theme
        t = TOKENS.get(theme, TOKENS["dark"])

        pixmap = QPixmap(_LOGO)
        if not pixmap.isNull():
            self.logo.setPixmap(pixmap.scaled(28, 28, Qt.KeepAspectRatio, Qt.SmoothTransformation))

        self.btn_home.setIcon(icon("home", t["muted"], 16))
        self.btn_search.setIcon(icon("search", t["muted"], 15))
        self.btn_theme.setIcon(icon("moon" if theme == "dark" else "sun", t["muted"], 16))
        self.btn_pipeline.setIcon(icon("menu", t["muted"], 16))
        self.btn_activity.setIcon(icon("activity", t["muted"], 16))

        self.setStyleSheet(f"""
            QWidget#topBar {{
                background-color: {t["panel"]};
                border-bottom: 1px solid {t["border"]};
            }}
            QLabel#brandName {{ color: {t["text"]}; font-size: 14px; font-weight: 700; }}
            QLabel#brandSub {{ color: {t["muted"]}; font-size: 9px; font-weight: 700; letter-spacing: 1.2px; }}
            QLabel#tinyLabel {{ color: {t["muted"]}; font-size: 9px; font-weight: 700; letter-spacing: 1px; }}
            QLabel#saveStatus {{ color: {t["success"]}; font-size: 12px; padding-left: 4px; }}
            QFrame#barDivider {{ color: {t["border"]}; max-width: 1px; margin: 10px 2px; }}
            QLineEdit {{
                background: transparent; border: 1px solid transparent; border-radius: 5px;
                color: {t["text"]}; font-size: 13px; font-weight: 600; padding: 1px 5px;
            }}
            QLineEdit:hover {{ background: {t["card"]}; border-color: {t["border"]}; }}
            QLineEdit:focus {{ background: {t["card"]}; border-color: {t["accent"]}; }}
            QComboBox {{
                background: {t["card"]}; color: {t["text"]}; border: 1px solid {t["border"]};
                border-radius: 6px; padding: 5px 8px; font-size: 12px;
            }}
            QPushButton#searchBtn {{
                color: {t["muted"]}; background: {t["card"]}; border: 1px solid {t["border"]};
                border-radius: 7px; padding: 0 10px; text-align: left; font-weight: 400;
            }}
            QPushButton#searchBtn:hover {{ border-color: {t["accent"]}; color: {t["text"]}; }}
            QPushButton#iconBtn {{
                background: transparent; border: 1px solid transparent; padding: 0; border-radius: 7px;
            }}
            QPushButton#iconBtn:hover {{ background: {t["card_hover"]}; border-color: {t["border"]}; }}
            QPushButton#iconBtn:checked {{ background: {t["card"]}; border-color: {t["border"]}; }}
            QPushButton#topAgentBtn {{
                background: {t["card"]}; color: {t["text"]};
                border: 1px solid {t["border"]}; border-radius: 6px;
                padding: 6px 12px; font-size: 12px; font-weight: 600;
            }}
            QPushButton#topAgentBtn:hover {{ border-color: {t["accent"]}; }}
            QPushButton#topExportBtn {{
                background: {t["accent"]}; color: {t["on_accent"]}; border: none;
                border-radius: 6px; padding: 7px 14px;
                font-size: 12px; font-weight: 700;
            }}
            QPushButton#topExportBtn:hover {{ background: {t["accent_hi"]}; }}
            QPushButton#workflowTab {{
                background: transparent; border: none; color: {t["muted"]};
                padding: 6px 10px; font-size: 12px; font-weight: 600;
                border-bottom: 2px solid transparent; border-radius: 0;
            }}
            QPushButton#workflowTab:hover {{ color: {t["text"]}; }}
            QPushButton#workflowTab:checked {{
                color: {t["text"]}; border-bottom: 2px solid {t["accent"]};
            }}
        """)

    def set_editor_actions_visible(self, visible: bool):
        try:
            from shiboken6 import isValid
            if not (isValid(self) and isValid(self.btn_agent_top)
                    and isValid(self.btn_export_top)):
                return
        except Exception:
            pass
        self.btn_agent_top.setVisible(visible)
        self.btn_export_top.setVisible(visible)
