"""Light-theme overrides for the hardcoded dark editor stylesheet."""

LIGHT_EDITOR_QSS = """
QWidget#assembleRoot { background:#F4F4F9; color:#14141F; }
QFrame#assemblePanel {
    background:#FFFFFF;
    border:1px solid #E1E1EC;
    border-radius:8px;
}
QFrame#assemblePanel QLabel { color:#14141F; }
QLabel#assembleTitle { color:#14141F; }
QLabel#panelTitle { color:#5D5D73; }
QLabel#assembleHint { color:#5D5D73; }
QLabel#projectBadge {
    color:#14141F; background:#FFFFFF; border:1px solid #E1E1EC;
}
QLabel#formatBadge {
    color:#5B3FD1; background:#F0EDFF; border:1px solid #D8CFFF;
}
QLabel#saveBadge { color:#047857; }
QPushButton, QToolButton {
    background:#FFFFFF; color:#14141F; border:1px solid #D8D8E6;
    border-radius:5px; padding:5px 9px;
}
QPushButton:hover, QToolButton:hover { background:#F0EEFC; border-color:#C9C0F5; }
QPushButton:pressed, QToolButton:pressed { background:#E7E2FB; }
QPushButton:disabled, QToolButton:disabled { color:#9A9AB0; background:#F5F5F9; }
QPushButton#assemblePrimary { background:#7C5CFF; color:#FFFFFF; border:none; }
QPushButton#assemblePrimary:hover { background:#8D73FF; }
QLineEdit#mediaSearch {
    background:#FFFFFF; color:#14141F; border:1px solid #D8D8E6;
}
QListWidget#mediaBin {
    background:#FFFFFF; color:#14141F; border:1px solid #E1E1EC;
}
QListWidget#mediaBin::item:selected {
    background:#EDE8FF; color:#14141F;
}
QLabel#timecode { color:#14141F; background:transparent; }
QTabBar#inspectorTabs::tab { color:#5D5D73; }
QTabBar#inspectorTabs::tab:selected { color:#14141F; border-bottom:2px solid #7C5CFF; }
QComboBox, QLineEdit {
    background:#FFFFFF; color:#14141F; border:1px solid #D8D8E6;
    border-radius:5px; padding:4px 8px;
}
QComboBox QAbstractItemView {
    background:#FFFFFF; color:#14141F; selection-background-color:#EDE8FF;
    selection-color:#14141F;
}
QTabWidget::pane { border:none; background:transparent; }
QTabBar::tab {
    background:transparent; color:#5D5D73;
    border-bottom:2px solid transparent; padding:5px 8px;
}
QTabBar::tab:selected { color:#14141F; border-bottom:2px solid #7C5CFF; }
QTabBar::tab:hover { color:#14141F; }
QTabBar#sequenceTabs::tab:selected {
    color:#14141F; border-bottom:2px solid #0891B2;
}
QTabBar#monitorTabs::tab { color:#5D5D73; }
QTabBar#monitorTabs::tab:selected {
    color:#14141F; border-bottom:2px solid #0891B2;
}
QTabWidget#inspectorTabs QTabBar::tab { color:#5D5D73; }
QTabWidget#inspectorTabs QTabBar::tab:selected {
    color:#14141F; border-bottom:2px solid #7C5CFF;
}
QTabBar#workspaceTabs::tab { color:#5D5D73; }
QTabBar#workspaceTabs::tab:selected { color:#14141F; background:#EDE8FF; }
QListWidget, QListWidget#mediaBin {
    background:#FFFFFF; color:#14141F; border:1px solid #E1E1EC;
}
QListWidget#mediaBin::item:selected {
    background:#EDE8FF; color:#14141F;
}
QScrollArea { background:transparent; border:none; }
QScrollBar:vertical { background:#F4F4F9; width:10px; }
QScrollBar::handle:vertical { background:#C9C9D8; border-radius:4px; min-height:24px; }
QSlider::groove:horizontal { background:#E1E1EC; height:4px; border-radius:2px; }
QSlider::handle:horizontal { background:#7C5CFF; width:12px; margin:-4px 0; border-radius:6px; }
QProgressBar { background:#EDEDF3; border:1px solid #E1E1EC; }
QMenu { background:#FFFFFF; color:#14141F; border:1px solid #E1E1EC; }
QMenu::item:selected { background:#EDE8FF; }
"""
