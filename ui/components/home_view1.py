import os
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QListWidgetItem, QFrame, QGraphicsDropShadowEffect, QLineEdit
)
from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QColor, QFont, QDragEnterEvent, QDropEvent, QPainter, QLinearGradient
from ui.theme.tokens import TOKENS, get_stylesheet

class HomeView(QWidget):
    newProjectClicked = Signal()
    openProjectClicked = Signal()
    settingsClicked = Signal()
    voicesClicked = Signal()
    helpClicked = Signal()
    projectSelected = Signal(str)
    filesDropped = Signal(list)
    themeToggled = Signal(str)
    fixSetupClicked = Signal()
    projectTypeChanged = Signal(str)

    def __init__(self, recent_projects=None, theme_name="dark", parent=None):
        super().__init__(parent)
        self.recent_projects = recent_projects or []
        self.theme_name = theme_name
        self.selected_type = "Video recap"
        self.setAcceptDrops(True)
        self.init_ui()

    def set_theme(self, theme_name):
        self.theme_name = theme_name
        self.setStyleSheet(get_stylesheet(theme_name))
        if hasattr(self, 'theme_toggle_btn'):
            self.theme_toggle_btn.setText("â˜€ï¸ Light Theme" if theme_name == "dark" else "ðŸŒ™ Dark Theme")
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        t = TOKENS.get(self.theme_name, TOKENS["dark"])
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        left_w = self.width() // 2
        grad = QLinearGradient(0, 0, left_w, 380)
        glow_color = QColor(124, 92, 255, 50 if self.theme_name == "dark" else 35)
        grad.setColorAt(0.0, glow_color)
        grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(0, 0, left_w, 400, grad)

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent):
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.toLocalFile()]
        if paths:
            self.filesDropped.emit(paths)
            event.acceptProposedAction()

    def init_ui(self):
        self.setStyleSheet(get_stylesheet(self.theme_name))
        t = TOKENS.get(self.theme_name, TOKENS["dark"])

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Main Split Content (Strictly matching original home_dark.png layout & spacing)
        split_widget = QWidget()
        split_layout = QHBoxLayout(split_widget)
        split_layout.setContentsMargins(0, 0, 0, 0)
        split_layout.setSpacing(0)

        # Left Column
        left_widget = QWidget()
        left_widget.setAutoFillBackground(False)
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(44, 44, 40, 44)
        left_layout.setSpacing(16)

        # Brand
        brand_layout = QHBoxLayout()
        brand_layout.setSpacing(12)
        logo_badge = QLabel("âš¡")
        logo_badge.setFixedSize(42, 42)
        logo_badge.setAlignment(Qt.AlignCenter)
        logo_badge.setStyleSheet(f"font-size: 20px; background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {t['accent']}, stop:1 {t['accent_2']}); border-radius: 12px; color: white;")
        brand_layout.addWidget(logo_badge)

        title_layout = QVBoxLayout()
        title_layout.setSpacing(2)
        brand_title = QLabel("Anime AI Studio")
        brand_title.setStyleSheet(f"font-size: 17px; font-weight: 700; color: {t['text']}; background: transparent;")
        brand_sub = QLabel("AI recap studio")
        brand_sub.setStyleSheet(f"font-size: 12px; color: {t['muted']}; background: transparent;")
        title_layout.addWidget(brand_title)
        title_layout.addWidget(brand_sub)
        brand_layout.addLayout(title_layout)
        brand_layout.addStretch()
        left_layout.addLayout(brand_layout)

        # H1 & Sub
        h1 = QLabel("Turn chapters and footage into finished recaps")
        h1.setWordWrap(True)
        h1.setStyleSheet(f"font-size: 30px; font-weight: 800; color: {t['text']}; background: transparent; letter-spacing: -0.4px; line-height: 1.2;")
        sub = QLabel("Pick what you're making, drop your files, and go straight to the workspace.")
        sub.setWordWrap(True)
        sub.setStyleSheet(f"font-size: 14px; color: {t['muted']}; background: transparent; margin-bottom: 10px;")
        left_layout.addWidget(h1)
        left_layout.addWidget(sub)

        # Project Type Cards (3)
        types_layout = QHBoxLayout()
        types_layout.setSpacing(10)

        self.type_buttons = {}
        type_data = [
            ("Video recap", "Anime or footage", "â–¶"),
            ("Comic recap", "Manga, manhwa, webtoon", "ðŸ“–"),
            ("Shorts", "Vertical 9:16 clips", "ðŸ“±")
        ]

        for name, desc, icon in type_data:
            btn = QPushButton()
            btn.setCheckable(True)
            btn.setObjectName("typeCard")
            btn.setCursor(Qt.PointingHandCursor)
            if name == self.selected_type:
                btn.setChecked(True)

            blayout = QVBoxLayout(btn)
            blayout.setSpacing(4)
            blayout.setContentsMargins(14, 14, 14, 14)

            icon_lbl = QLabel(icon)
            icon_lbl.setStyleSheet(f"color: {t['accent_2']}; font-size: 18px; background: transparent;")
            title_lbl = QLabel(name)
            title_lbl.setStyleSheet(f"font-size: 13.5px; font-weight: 700; color: {t['text']}; background: transparent;")
            desc_lbl = QLabel(desc)
            desc_lbl.setStyleSheet(f"font-size: 12px; color: {t['muted']}; background: transparent;")

            blayout.addWidget(icon_lbl)
            blayout.addWidget(title_lbl)
            blayout.addWidget(desc_lbl)

            btn.clicked.connect(lambda checked, n=name: self.select_project_type(n))
            types_layout.addWidget(btn)
            self.type_buttons[name] = btn

        left_layout.addLayout(types_layout)

        # Action Buttons Row
        row_btns = QHBoxLayout()
        row_btns.setSpacing(10)

        self.btn_new = QPushButton("âž• New Project")
        self.btn_new.setObjectName("primaryBtn")
        self.btn_new.setCursor(Qt.PointingHandCursor)
        self.btn_new.clicked.connect(self.newProjectClicked.emit)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(24)
        shadow.setColor(QColor(124, 92, 255, 60 if self.theme_name=="dark" else 35))
        shadow.setOffset(0, 8)
        self.btn_new.setGraphicsEffect(shadow)

        self.btn_open = QPushButton("ðŸ“‚ Open Project")
        self.btn_open.setObjectName("secondaryBtn")
        self.btn_open.setCursor(Qt.PointingHandCursor)
        self.btn_open.clicked.connect(self.openProjectClicked.emit)

        row_btns.addWidget(self.btn_new, stretch=1)
        row_btns.addWidget(self.btn_open, stretch=1)
        left_layout.addLayout(row_btns)

        # Single Dashed Drop Zone
        self.drop_frame = QFrame()
        self.drop_frame.setObjectName("dropZone")
        self.drop_frame.setCursor(Qt.PointingHandCursor)
        drop_layout = QVBoxLayout(self.drop_frame)
        drop_layout.setContentsMargins(20, 22, 20, 22)
        drop_lbl = QLabel("Drop a video, images, PDF or folder here to start")
        drop_lbl.setAlignment(Qt.AlignCenter)
        drop_lbl.setStyleSheet(f"color: {t['muted']}; font-size: 13px; background: transparent;")
        drop_layout.addWidget(drop_lbl)

        self.drop_frame.dragEnterEvent = self.dragEnterEvent
        self.drop_frame.dropEvent = self.dropEvent
        left_layout.addWidget(self.drop_frame)

        # Links & Theme Toggle Button
        links_layout = QHBoxLayout()
        links_layout.setSpacing(16)

        link_settings = QPushButton("âš™ï¸ Settings and API keys")
        link_settings.setObjectName("linkBtn")
        link_settings.clicked.connect(self.settingsClicked.emit)

        link_voices = QPushButton("ðŸŽ™ï¸ Voices")
        link_voices.setObjectName("linkBtn")
        link_voices.clicked.connect(self.voicesClicked.emit)

        link_help = QPushButton("â“ Help")
        link_help.setObjectName("linkBtn")
        link_help.clicked.connect(self.helpClicked.emit)

        self.theme_toggle_btn = QPushButton("â˜€ï¸ Light Theme" if self.theme_name == "dark" else "ðŸŒ™ Dark Theme")
        self.theme_toggle_btn.setObjectName("themeToggleBtn")
        self.theme_toggle_btn.setCursor(Qt.PointingHandCursor)
        self.theme_toggle_btn.clicked.connect(self.toggle_theme_clicked)

        links_layout.addWidget(link_settings)
        links_layout.addWidget(link_voices)
        links_layout.addWidget(link_help)
        links_layout.addStretch()
        links_layout.addWidget(self.theme_toggle_btn)

        left_layout.addLayout(links_layout)

        left_layout.addStretch()
        split_layout.addWidget(left_widget, stretch=105)

        # Right Column
        right_widget = QFrame()
        right_widget.setObjectName("panelFrame")
        right_widget.setAutoFillBackground(False)
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(36, 44, 36, 44)
        right_layout.setSpacing(16)

        rh_layout = QHBoxLayout()
        rh_title = QLabel("Recent projects")
        rh_title.setStyleSheet(f"font-size: 15px; font-weight: 700; color: {t['text']}; background: transparent;")
        rh_layout.addWidget(rh_title)
        rh_layout.addStretch()

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search")
        self.search_input.setObjectName("searchBox")
        self.search_input.textChanged.connect(self.filter_recent)
        self.search_input.setVisible(len(self.recent_projects) >= 6)
        rh_layout.addWidget(self.search_input)
        right_layout.addLayout(rh_layout)

        self.recent_list = QListWidget()
        self.recent_list.setObjectName("recentList")
        self.recent_list.itemDoubleClicked.connect(lambda item: self.projectSelected.emit(item.data(Qt.UserRole)))
        right_layout.addWidget(self.recent_list, stretch=1)

        # Readiness Box
        ready_frame = QFrame()
        ready_frame.setObjectName("readyBox")
        ready_layout = QHBoxLayout(ready_frame)
        ready_layout.setContentsMargins(14, 11, 14, 11)

        ready_dot = QLabel("â—")
        ready_dot.setStyleSheet(f"color: {t['warning']}; font-size: 10px; background: transparent;")
        ready_text = QLabel("2 setup items need attention (voice model, GPU encoder)")
        ready_text.setStyleSheet(f"color: {t['muted']}; font-size: 12.5px; background: transparent;")

        fix_btn = QPushButton("Fix")
        fix_btn.setObjectName("linkBtn")
        fix_btn.setStyleSheet(f"color: {t['accent_2']}; font-weight: 600; background: transparent; border: none;")
        fix_btn.clicked.connect(self.fixSetupClicked.emit)

        ready_layout.addWidget(ready_dot)
        ready_layout.addWidget(ready_text)
        ready_layout.addStretch()
        ready_layout.addWidget(fix_btn)
        right_layout.addWidget(ready_frame)

        split_layout.addWidget(right_widget, stretch=100)
        main_layout.addWidget(split_widget, stretch=1)

        # Bottom Footer Stat Bar (.stat)
        stat_bar = QFrame()
        stat_bar.setObjectName("statBarFrame")
        stat_layout = QHBoxLayout(stat_bar)
        stat_layout.setContentsMargins(18, 8, 18, 8)

        v_lbl = QLabel("v1.1.0")
        v_lbl.setStyleSheet(f"color: {t['muted']}; font-size: 12px; background: transparent;")
        r_lbl = QLabel("Ready")
        r_lbl.setStyleSheet(f"color: {t['muted']}; font-size: 12px; background: transparent;")
        sp_lbl = QLabel("")
        sp_lbl.setStyleSheet("background: transparent;")
        cmd_lbl = QLabel("Press Ctrl K for commands")
        cmd_lbl.setStyleSheet(f"color: {t['muted']}; font-size: 12px; background: transparent;")

        stat_layout.addWidget(v_lbl)
        stat_layout.addWidget(r_lbl)
        stat_layout.addWidget(sp_lbl, stretch=1)
        stat_layout.addWidget(cmd_lbl)
        main_layout.addWidget(stat_bar)

        self.populate_recent()

    def select_project_type(self, name):
        self.selected_type = name
        for k, btn in self.type_buttons.items():
            btn.setChecked(k == name)
        self.projectTypeChanged.emit(name)

    def toggle_theme_clicked(self):
        new_theme = "light" if self.theme_name == "dark" else "dark"
        self.set_theme(new_theme)
        self.themeToggled.emit(new_theme)

    def populate_recent(self, query=""):
        self.recent_list.clear()
        projects = self.recent_projects
        if os.path.exists("project.json") and "project.json" not in projects:
            projects = ["project.json"] + projects

        if not projects:
            item = QListWidgetItem("No recent projects")
            item.setFlags(Qt.NoItemFlags)
            self.recent_list.addItem(item)
            return

        for p in projects:
            if query and query.lower() not in p.lower():
                continue

            row_widget = QWidget()
            row_widget.setAutoFillBackground(False)
            row_layout = QHBoxLayout(row_widget)
            row_layout.setContentsMargins(8, 8, 8, 8)
            row_layout.setSpacing(14)

            th = QLabel()
            th.setFixedSize(96, 58)
            th.setStyleSheet("border-radius: 9px; background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #5b3df5, stop:1 #22d3ee);")
            row_layout.addWidget(th)

            meta_layout = QVBoxLayout()
            meta_layout.setSpacing(3)

            proj_name = os.path.basename(os.path.dirname(os.path.abspath(p))) or "Anime Episode Recap"
            name_lbl = QLabel(proj_name)
            name_lbl.setStyleSheet("font-weight: 700; font-size: 13px; background: transparent;")

            time_lbl = QLabel("Edited 2 hours ago")
            time_lbl.setStyleSheet("color: #9a9ab0; font-size: 12px; background: transparent;")

            chips_layout = QHBoxLayout()
            chips_layout.setSpacing(6)
            chips_layout.setContentsMargins(0, 0, 0, 0)

            chip1 = QLabel("Comic")
            chip1.setObjectName("chip")
            chip2 = QLabel("Script needs review")
            chip2.setObjectName("chipWarning")

            chips_layout.addWidget(chip1)
            chips_layout.addWidget(chip2)
            chips_layout.addStretch()

            meta_layout.addWidget(name_lbl)
            meta_layout.addWidget(time_lbl)
            meta_layout.addLayout(chips_layout)
            row_layout.addLayout(meta_layout, stretch=1)

            open_lbl = QLabel("Open")
            open_lbl.setObjectName("openLink")
            row_layout.addWidget(open_lbl)

            item = QListWidgetItem()
            item.setSizeHint(row_widget.sizeHint())
            item.setData(Qt.UserRole, p)

            self.recent_list.addItem(item)
            self.recent_list.setItemWidget(item, row_widget)

    def filter_recent(self, query):
        self.populate_recent(query)

