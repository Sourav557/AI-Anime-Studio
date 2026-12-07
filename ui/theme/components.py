"""Application QSS for the editor shell and its pages."""

from ui.theme.tokens import TOKENS


def build_component_qss(theme_name: str = "dark") -> str:
    t = TOKENS.get(theme_name, TOKENS["dark"])

    return f"""
QMainWindow, QWidget#editorRoot {{
    background-color: {t["background"]};
    color: {t["text"]};
}}
QWidget {{
    color: {t["text"]};
    font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, Roboto, sans-serif;
    font-size: 13px;
}}
QCheckBox {{ color: {t["text"]}; spacing: 8px; }}
QCheckBox::indicator {{
    width: 14px; height: 14px; border-radius: 3px;
    border: 1px solid {t["border"]}; background: {t["panel"]};
}}
QCheckBox::indicator:hover {{ border-color: {t["accent"]}; }}
QCheckBox::indicator:checked {{
    background: {t["accent"]}; border: 1px solid {t["accent"]};
}}
QCheckBox::indicator:disabled {{ opacity: 0.45; }}
QWidget#pageRoot, QWidget#pageCanvas {{
    background-color: {t["background"]};
}}
QStackedWidget {{
    background-color: {t["background"]};
}}
QStackedWidget > QWidget {{
    background-color: {t["background"]};
}}
QFrame#panelCard {{
    background-color: {t["panel"]};
    border: 1px solid {t["border"]};
    border-radius: 10px;
}}

QMenuBar {{
    background-color: {t["panel"]};
    border-bottom: 1px solid {t["border"]};
    padding: 0 10px;
    color: {t["muted"]};
    font-size: 12px;
}}
QMenuBar::item {{
    background: transparent;
    padding: 5px 9px;
    margin: 2px 1px;
    border-radius: 5px;
}}
QMenuBar::item:selected {{ background-color: {t["card_hover"]}; color: {t["text"]}; }}
QMenuBar::item:pressed {{ background-color: {t["card_hover"]}; color: {t["text"]}; }}
QMenu {{
    background-color: {t["card"]};
    border: 1px solid {t["border"]};
    border-radius: 8px;
    padding: 5px;
    color: {t["text"]};
    font-size: 12px;
}}
QMenu::item {{
    padding: 6px 28px 6px 26px;
    border-radius: 5px;
    background: transparent;
}}
QMenu::item:selected {{ background-color: {t["accent"]}; color: #ffffff; }}
QMenu::item:disabled {{ color: {t["muted"]}; }}
QMenu::separator {{ height: 1px; background: {t["border"]}; margin: 5px 9px; }}
QMenu::icon {{ padding-left: 8px; }}

QStatusBar {{
    background-color: {t["panel"]};
    color: {t["muted"]};
    border-top: 1px solid {t["border"]};
    font-size: 11px;
    min-height: 22px;
}}
QStatusBar::item {{ border: none; }}

QPushButton {{
    background-color: {t["card"]};
    color: {t["text"]};
    border: 1px solid {t["border"]};
    padding: 7px 14px;
    border-radius: 7px;
    font-weight: 600;
    min-height: 26px;
}}
QPushButton:hover {{ background-color: {t["card_hover"]}; border-color: {t["accent"]}; }}
QPushButton:pressed {{ background-color: {t["panel"]}; }}
QPushButton:disabled {{ color: {t["muted"]}; border-color: {t["border"]}; }}
QPushButton#primaryBtn {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {t["accent"]}, stop:1 #5b8cff);
    color: #ffffff;
    border: none;
}}
QPushButton#primaryBtn:hover {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #8d70ff, stop:1 #6e9bff); }}
QPushButton#secondaryBtn {{ background: transparent; }}
QPushButton#dangerBtn {{ color: {t["danger"]}; border-color: {t["danger"]}; background: transparent; }}
QPushButton#dangerBtn:hover {{ background: {t["danger"]}; color: #ffffff; }}
QPushButton#ghostBtn {{ background: transparent; border-color: transparent; color: {t["muted"]}; }}
QPushButton#ghostBtn:hover {{ background: {t["card_hover"]}; color: {t["text"]}; }}
QPushButton#iconBtn {{
    background: transparent; border: 1px solid transparent; padding: 0;
    border-radius: 7px; min-height: 28px;
}}
QPushButton#iconBtn:hover {{ background: {t["card_hover"]}; border-color: {t["border"]}; }}
QPushButton#panelHandle {{
    background-color: {t["panel"]};
    color: {t["muted"]};
    border: none;
    border-right: 1px solid {t["border"]};
    border-left: 1px solid {t["border"]};
    border-radius: 0;
    font-size: 15px;
    padding: 0;
}}
QPushButton#panelHandle:hover {{
    background-color: {t["card_hover"]};
    color: {t["accent"]};
}}
QPushButton#segBtn {{
    background: transparent; border: 1px solid transparent; color: {t["muted"]};
    padding: 6px 14px; border-radius: 6px; font-weight: 600;
}}
QPushButton#segBtn:hover {{ color: {t["text"]}; background: {t["card_hover"]}; }}
QPushButton#segBtn:checked {{
    background: {t["card"]}; color: {t["text"]}; border-color: {t["border"]};
}}
QPushButton#searchBtn {{
    text-align: left; color: {t["muted"]}; background: {t["card"]};
    border: 1px solid {t["border"]}; border-radius: 7px; padding: 0 10px;
    font-weight: 400;
}}

QLineEdit, QTextEdit, QPlainTextEdit {{
    background-color: {t["card"]};
    border: 1px solid {t["border"]};
    color: {t["text"]};
    border-radius: 7px;
    padding: 7px 9px;
    selection-background-color: {t["accent"]};
    selection-color: #ffffff;
}}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {{ border: 1px solid {t["accent"]}; }}
QLineEdit:disabled, QTextEdit:disabled {{ color: {t["muted"]}; }}

QComboBox {{
    background-color: {t["card"]};
    color: {t["text"]};
    border: 1px solid {t["border"]};
    border-radius: 7px;
    padding: 6px 9px;
    min-height: 24px;
}}
QComboBox:hover {{ border-color: {t["accent"]}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{
    background-color: {t["card"]};
    color: {t["text"]};
    border: 1px solid {t["border"]};
    selection-background-color: {t["accent"]};
    selection-color: #ffffff;
    outline: none;
}}

QListWidget#mediaList {{
    background: transparent; border: none;
}}
QListWidget, QTreeWidget, QTableWidget {{
    background-color: {t["panel"]};
    border: 1px solid {t["border"]};
    border-radius: 8px;
    outline: none;
    alternate-background-color: {t["card"]};
}}
QListWidget::item {{
    padding: 6px; border-radius: 8px; color: {t["text"]};
    background-color: {t["card"]}; border: 1px solid {t["border"]};
}}
QListWidget::item:selected {{ background: {t["accent"]}; color: #ffffff; border-color: {t["accent"]}; }}
QListWidget::item:hover {{ background: {t["card_hover"]}; border-color: {t["accent"]}; }}
QTableWidget {{
    gridline-color: {t["border"]};
    selection-background-color: {t["card_hover"]};
    selection-color: {t["text"]};
}}
QHeaderView::section {{
    background-color: {t["panel"]};
    color: {t["muted"]};
    border: none;
    border-bottom: 1px solid {t["border"]};
    padding: 7px 8px;
    font-size: 11px;
    font-weight: 700;
}}
QTableCornerButton::section {{ background: {t["panel"]}; border: none; }}

QTabWidget::pane {{ border: none; background: transparent; }}
QTabBar::tab {{
    background: transparent; color: {t["muted"]}; padding: 7px 13px;
    border: 1px solid transparent; border-radius: 6px; margin-right: 2px;
}}
QTabBar::tab:hover {{ color: {t["text"]}; background: {t["card_hover"]}; }}
QTabBar::tab:selected {{ color: {t["text"]}; background: {t["card"]}; border-color: {t["border"]}; }}

QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {t["border"]}; border-radius: 4px; min-height: 24px; }}
QScrollBar::handle:vertical:hover {{ background: {t["muted"]}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 8px; }}
QScrollBar::handle:horizontal {{ background: {t["border"]}; border-radius: 4px; min-width: 24px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}

QLabel {{ background: transparent; color: {t["text"]}; }}
QLabel#pageTitle {{ font-size: 22px; font-weight: 700; color: {t["text"]}; }}
QLabel#pageSubtitle {{ font-size: 13px; color: {t["muted"]}; }}
QLabel#sectionTitle {{ font-size: 13px; font-weight: 700; color: {t["text"]}; }}
QLabel#muted {{ color: {t["muted"]}; }}
QLabel#pill {{
    color: {t["accent"]}; background: {t["card_hover"]}; border: 1px solid {t["border"]};
    border-radius: 8px; padding: 2px 7px; font-size: 10px; font-weight: 700;
}}
QLabel#previewBox {{
    background-color: {t["card"]}; color: {t["muted"]};
    border: 1px dashed {t["border"]}; border-radius: 8px;
}}
QTextEdit#diagnosticsBox {{
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 11px;
}}
QToolTip {{
    background-color: {t["card"]}; color: {t["text"]};
    border: 1px solid {t["border"]}; padding: 5px 8px; border-radius: 5px;
}}

QMessageBox {{
    background-color: {t["panel"]};
}}
QMessageBox QLabel {{
    background: transparent;
    color: {t["text"]};
    font-size: 12px;
}}
QMessageBox QLabel#qt_msgbox_label {{
    color: {t["text"]};
    min-width: 300px;
}}
QMessageBox QLabel#qt_msgbox_informativelabel {{
    color: {t["muted"]};
    font-size: 11px;
}}
QMessageBox QLabel#qt_msgboxex_icon_label {{
    min-width: 0;
    background: transparent;
}}
QMessageBox QPushButton {{
    min-width: 74px;
    min-height: 28px;
}}
QInputDialog {{
    background-color: {t["panel"]};
}}
QInputDialog QLabel {{
    background: transparent;
    color: {t["text"]};
    font-size: 12px;
}}
QInputDialog QTextEdit, QInputDialog QLineEdit {{
    background-color: {t["card"]};
    color: {t["text"]};
    border: 1px solid {t["border"]};
    border-radius: 6px;
    padding: 6px;
}}
QInputDialog QPushButton {{
    min-width: 74px;
    min-height: 28px;
}}
"""
