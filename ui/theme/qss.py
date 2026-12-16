"""Application stylesheet generated from design tokens.

One QSS for the whole app (Premiere conventions, CapCut ease): panels,
buttons by objectName (primaryBtn/secondaryBtn/ghostBtn/dangerBtn),
inputs, tabs, menus, scrollbars, dialogs, timeline chrome. Colors, type,
and radius come only from ui.theme.tokens.
"""
from __future__ import annotations

from ui.theme.tokens import FONT_FAMILY, MONO_FAMILY, RADIUS, TYPE, get_tokens


def build_app_qss(theme_name: str = "dark") -> str:
    t = get_tokens(theme_name)
    bg, panel, card, hover = t["background"], t["panel"], t["card"], t["card_hover"]
    border, text, muted, faint = t["border"], t["text"], t["muted"], t["faint"]
    accent, accent_hi, accent_lo = t["accent"], t["accent_hi"], t["accent_lo"]
    accent_text, teal, amber = t["accent_text"], t["teal"], t["amber"]
    danger, on_accent = t["danger"], t["on_accent"]
    rc, rk = RADIUS["control"], RADIUS["card"]
    body, sec, label = TYPE["body"], TYPE["secondary"], TYPE["label"]
    grad = (f"qlineargradient(x1:0,y1:0,x2:0,y2:1,"
            f"stop:0 {accent_hi},stop:1 {accent_lo})")
    return f"""
QMainWindow, QWidget#editorRoot, QWidget#assembleRoot, QWidget#homeRoot,
QWidget#pageRoot, QStackedWidget, QStackedWidget > QWidget {{
    background-color: {bg}; color: {text};
}}
QWidget {{ color: {text}; font-family: {FONT_FAMILY}; font-size: {body}px; }}
QLabel {{ background: transparent; }}
QLabel#muted, QLabel#fieldHint, QLabel#assembleHint, QLabel#agentHint {{
    color: {muted}; font-size: {sec}px; background: transparent; }}
QLabel#panelTitle, QLabel#assembleTitle {{
    font-size: {TYPE['panel_title']}px; font-weight: 700; background: transparent; }}
QLabel#sectionLabel, QLabel#fieldLabel {{
    color: {faint}; font-size: {label}px; font-weight: 700;
    letter-spacing: 1px; background: transparent; }}
QLabel#pageTitle {{ font-size: 20px; font-weight: 700; background: transparent; }}
QLabel#pageSubtitle {{ color: {muted}; font-size: {sec}px; background: transparent; }}
QLabel#timecode {{ font-family: {MONO_FAMILY}; color: {muted}; background: transparent; }}
QLabel#chip {{ font-size: 11px; padding: 2px 8px; border-radius: 999px;
    border: 1px solid {border}; color: {muted}; background: transparent; }}
QLabel#chipWarning {{ font-size: 11px; padding: 2px 8px; border-radius: 999px;
    border: 1px solid {amber}; color: {amber}; background: transparent; }}

/* Panels: flat, 1px dividers (Premiere panel discipline) */
QFrame#panelCard, QWidget#assemblePanel, QWidget#activityPanel,
QWidget#agentDock, QWidget#mediaBin {{
    background-color: {panel}; border: 1px solid {border}; border-radius: {rk}px; }}
QFrame#panelFrame {{ background-color: {panel}; border-left: 1px solid {border}; }}
QFrame#statBarFrame {{ background-color: {panel}; border-top: 1px solid {border}; }}
QFrame#barDivider {{ background-color: {border}; max-width: 1px; }}
QSplitter::handle {{ background-color: {border}; }}
QSplitter::handle:hover {{ background-color: {accent}; }}

/* Buttons */
QPushButton {{
    background-color: {card}; color: {text}; border: 1px solid {border};
    border-radius: {rc}px; padding: 6px 12px; font-size: {body}px;
    font-weight: 600; min-height: 18px; }}
QPushButton:hover {{ background-color: {hover}; border-color: {accent}; }}
QPushButton:pressed {{ background-color: {hover}; }}
QPushButton:disabled {{ color: {faint}; background-color: {panel}; }}
QPushButton:focus {{ border: 2px solid {accent_text}; padding: 5px 11px; }}
QPushButton#primaryBtn, QPushButton#exportPrimary, QPushButton#agentPrimary,
QPushButton#assemblePrimary, QPushButton#memoryPrimary {{
    background: {grad}; border: none; color: {on_accent};
    border-radius: {rc}px; padding: 7px 16px; font-weight: 700; }}
QPushButton#primaryBtn:hover, QPushButton#exportPrimary:hover,
QPushButton#agentPrimary:hover, QPushButton#assemblePrimary:hover {{
    background: {accent_hi}; border: none; }}
QPushButton#secondaryBtn {{ background-color: {card}; border: 1px solid {border}; }}
QPushButton#ghostBtn, QPushButton#iconBtn, QPushButton#panelCollapse {{
    background: transparent; border: none; color: {muted}; padding: 5px 8px; }}
QPushButton#ghostBtn:hover, QPushButton#iconBtn:hover,
QPushButton#panelCollapse:hover {{ background-color: {hover}; color: {text}; }}
QPushButton#dangerBtn {{ background-color: transparent; border: 1px solid {danger};
    color: {danger}; }}
QPushButton#dangerBtn:hover {{ background-color: {danger}; color: {on_accent}; }}
QPushButton#linkBtn, QPushButton#link {{ background: transparent; border: none;
    color: {muted}; text-align: left; padding: 2px 0; font-weight: 500; }}
QPushButton#linkBtn:hover, QPushButton#link:hover {{ color: {accent_text}; }}
QPushButton#segBtn {{ background-color: {panel}; border: 1px solid {border};
    border-radius: {rc}px; padding: 5px 12px; color: {muted}; }}
QPushButton#segBtn:checked {{ background-color: {hover}; color: {text};
    border-color: {accent}; }}
QPushButton#panelHandle {{ background-color: {panel}; border: none;
    border-right: 1px solid {border}; color: {muted}; border-radius: 0; }}
QPushButton#panelHandle:hover {{ color: {text}; background-color: {hover}; }}
QPushButton#themeToggleBtn {{ border: 1px solid {border}; border-radius: {rc}px;
    padding: 5px 12px; font-size: {sec}px; background: {card}; color: {text}; }}
QPushButton#typeCard {{ background-color: {card}; border: 1px solid {border};
    border-radius: {rk}px; text-align: left; padding: 0; }}
QPushButton#typeCard:hover {{ background-color: {hover}; border-color: {accent}; }}
QPushButton#typeCard:checked {{ border: 2px solid {accent};
    background-color: {hover}; }}

/* Inputs */
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background-color: {card}; color: {text}; border: 1px solid {border};
    border-radius: {rc}px; padding: 6px 10px; font-size: {body}px;
    selection-background-color: {accent}; selection-color: {on_accent}; }}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus,
QDoubleSpinBox:focus, QComboBox:focus {{ border: 1px solid {accent}; }}
QLineEdit:disabled, QComboBox:disabled {{ color: {faint}; background-color: {panel}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background-color: {card}; color: {text};
    border: 1px solid {border}; border-radius: {rc}px; padding: 4px;
    selection-background-color: {hover}; outline: none; }}
QCheckBox, QRadioButton {{ color: {text}; spacing: 8px; background: transparent; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 16px; height: 16px;
    border: 1px solid {border}; border-radius: 4px; background-color: {card}; }}
QRadioButton::indicator {{ border-radius: 8px; }}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {{
    background-color: {accent}; border-color: {accent}; }}
QSlider::groove:horizontal {{ height: 4px; background: {border};
    border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {accent}; border-radius: 2px; }}
QSlider::handle:horizontal {{ width: 14px; height: 14px; margin: -5px 0;
    border-radius: 7px; background: {text}; border: 1px solid {border}; }}
QSlider::handle:horizontal:hover {{ background: {accent_text}; }}
QProgressBar {{ background-color: {card}; border: 1px solid {border};
    border-radius: 4px; height: 8px; text-align: center; color: {muted};
    font-size: 10px; }}
QProgressBar::chunk {{ background: {grad}; border-radius: 3px; }}

/* Tabs: active = raised bg + accent underline (CapCut/Premiere) */
QTabWidget::pane {{ background-color: {panel}; border: 1px solid {border};
    border-radius: {rk}px; top: -1px; }}
QTabBar::tab {{ background: transparent; color: {muted}; padding: 7px 14px;
    font-size: {body}px; font-weight: 600; border: none;
    border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {text}; background-color: {card};
    border-bottom: 2px solid {accent}; }}
QTabBar::tab:hover {{ color: {text}; }}

/* Lists / trees / tables */
QListWidget, QTreeWidget, QTableWidget {{ background-color: {panel};
    color: {text}; border: 1px solid {border}; border-radius: {rk}px;
    outline: none; alternate-background-color: {card}; }}
QListWidget::item, QTreeWidget::item {{ padding: 6px 8px; border-radius: 5px; }}
QListWidget::item:hover, QTreeWidget::item:hover {{ background-color: {hover}; }}
QListWidget::item:selected, QTreeWidget::item:selected,
QTableWidget::item:selected {{ background-color: {hover}; color: {text}; }}
QHeaderView::section {{ background-color: {panel}; color: {muted};
    border: none; border-bottom: 1px solid {border}; padding: 6px 8px;
    font-size: {sec}px; font-weight: 700; }}
QListWidget#recentList {{ background-color: transparent; border: none; }}
QListWidget#recentList::item {{ background-color: {card};
    border: 1px solid {border}; border-radius: {rk}px;
    margin-bottom: 10px; padding: 4px; }}
QListWidget#recentList::item:hover {{ background-color: {hover};
    border-color: {accent}; }}

/* Scrollbars: thin, dark, accent on hover */
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0; }}
QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{
    background: {border}; border-radius: 5px; min-height: 32px; min-width: 32px; }}
QScrollBar::handle:hover {{ background: {accent}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollArea {{ border: none; background: transparent; }}

/* Menus, tooltips, dialogs, status */
QMenuBar {{ background-color: {panel}; border-bottom: 1px solid {border};
    padding: 0 10px; color: {muted}; font-size: {sec}px; }}
QMenuBar::item {{ background: transparent; padding: 5px 9px; margin: 2px 1px;
    border-radius: 5px; }}
QMenuBar::item:selected, QMenuBar::item:pressed {{
    background-color: {hover}; color: {text}; }}
QMenu {{ background-color: {card}; border: 1px solid {border};
    border-radius: 8px; padding: 5px; color: {text}; font-size: {sec}px; }}
QMenu::item {{ padding: 6px 28px 6px 26px; border-radius: 5px;
    background: transparent; }}
QMenu::item:selected {{ background-color: {accent}; color: {on_accent}; }}
QMenu::item:disabled {{ color: {faint}; }}
QMenu::separator {{ height: 1px; background: {border}; margin: 5px 9px; }}
QToolTip {{ background-color: {card}; color: {text};
    border: 1px solid {border}; border-radius: 6px; padding: 5px 8px;
    font-size: {sec}px; }}
QDialog, QMessageBox {{ background-color: {panel}; color: {text}; }}
QLabel#dialogTitle {{ font-size: {TYPE['dialog_title']}px; font-weight: 700;
    background: transparent; }}
QLabel#dialogSubtitle {{ color: {muted}; background: transparent; }}
QStatusBar {{ background-color: {panel}; color: {muted};
    border-top: 1px solid {border}; font-size: 11px; min-height: 22px; }}
QStatusBar::item {{ border: none; }}
QFrame#dropZone {{ background-color: transparent;
    border: 1.5px dashed {border}; border-radius: {rk}px; }}
QFrame#dropZone:hover {{ border-color: {accent}; background-color: {t['glow']}; }}
QFrame#readyBox {{ background-color: {card}; border: 1px solid {border};
    border-radius: {rk}px; }}
QLabel#successText {{ color: {teal}; background: transparent; }}
QLabel#warningText {{ color: {amber}; background: transparent; }}
QLabel#errorText {{ color: {danger}; background: transparent; }}
"""
