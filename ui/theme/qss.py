"""Application stylesheet generated from design tokens.

One QSS for the whole app (Premiere conventions, CapCut ease): panels,
buttons by objectName (primaryBtn/secondaryBtn/ghostBtn/dangerBtn),
inputs, tabs, menus, scrollbars, dialogs, timeline chrome. Colors, type,
and radius come only from ui.theme.tokens.
"""
from __future__ import annotations

import os

from ui.theme.tokens import FONT_FAMILY, MONO_FAMILY, RADIUS, TYPE, get_tokens

_ASSETS = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "assets")


def _asset(name: str) -> str:
    return os.path.join(_ASSETS, name).replace("\\", "/")


def build_app_qss(theme_name: str = "dark") -> str:
    t = get_tokens(theme_name)
    bg, panel, card, hover = t["background"], t["panel"], t["card"], t["card_hover"]
    border, text, muted, faint = t["border"], t["text"], t["muted"], t["faint"]
    accent, accent_hi, accent_lo = t["accent"], t["accent_hi"], t["accent_lo"]
    accent_text, teal, amber = t["accent_text"], t["teal"], t["amber"]
    danger, on_accent = t["danger"], t["on_accent"]
    surface, raised, inset = t["surface"], t["raised"], t["inset"]
    border_strong = t["border_strong"]
    accent_soft, accent_soft2 = t["accent_soft"], t["accent_soft_strong"]
    teal_soft, amber_soft, danger_soft = (t["teal_soft"], t["amber_soft"],
                                          t["danger_soft"])
    check_svg = _asset("check.svg")
    chev_down, chev_up = _asset("chevron-down.svg"), _asset("chevron-up.svg")
    rc, rk = RADIUS["control"], RADIUS["card"]
    body, sec, label = TYPE["body"], TYPE["secondary"], TYPE["label"]
    # Flat primary fill: gradient primaries read as AI-slop (Unslop/Hallmark
    # audit); accent_lo also gives white text 5.2:1 vs 4.35:1 on accent.
    grad = accent_lo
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
QLabel#fieldLabel11 {{ color: {muted}; font-size: 11px; background: transparent; }}
QLabel#hintLabel10 {{ color: {faint}; font-size: 10px; background: transparent; }}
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
    background-color: {raised}; color: {text}; border: 1px solid {border};
    border-radius: {rc}px; padding: 8px 12px; font-size: {body}px;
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
    background: transparent; border: none; color: {muted}; padding: 4px 8px; }}
QPushButton#ghostBtn:hover, QPushButton#iconBtn:hover,
QPushButton#panelCollapse:hover {{ background-color: {hover}; color: {text}; }}
QPushButton#dangerBtn {{ background-color: transparent; border: 1px solid {danger};
    color: {danger}; }}
QPushButton#dangerBtn:hover {{ background-color: {danger}; color: {on_accent}; }}
QPushButton#linkBtn, QPushButton#link {{ background: transparent; border: none;
    color: {muted}; text-align: left; padding: 2px 0; font-weight: 500; }}
QPushButton#linkBtn:hover, QPushButton#link:hover {{ color: {accent_text}; }}
QPushButton#segBtn {{ background-color: {panel}; border: 1px solid {border};
    border-radius: {rc}px; padding: 8px 12px; color: {muted}; }}
QPushButton#segBtn:checked {{ background-color: {hover}; color: {text};
    border-color: {accent}; }}
QPushButton#panelHandle {{ background-color: {panel}; border: none;
    border-right: 1px solid {border}; color: {muted}; border-radius: 0; }}
QPushButton#panelHandle:hover {{ color: {text}; background-color: {hover}; }}
QPushButton#themeToggleBtn {{ border: 1px solid {border}; border-radius: {rc}px;
    padding: 4px 12px; font-size: {sec}px; background: {card}; color: {text}; }}
QPushButton#typeCard {{ background-color: {card}; border: 1px solid {border};
    border-radius: {rk}px; text-align: left; padding: 0; }}
QPushButton#typeCard:hover {{ background-color: {hover}; border-color: {accent}; }}
QPushButton#typeCard:checked {{ border: 2px solid {accent};
    background-color: {hover}; }}

/* Inputs */
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background-color: {inset}; color: {text}; border: 1px solid {border};
    border-radius: {rc}px; padding: 8px 12px; font-size: {body}px;
    selection-background-color: {accent}; selection-color: {on_accent}; }}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus,
QDoubleSpinBox:focus, QComboBox:focus {{ border: 1px solid {accent}; }}
QLineEdit:disabled, QComboBox:disabled {{ color: {faint}; background-color: {panel}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox::down-arrow {{ image: url({chev_down}); width: 14px; height: 14px; }}
QSpinBox::up-button, QDoubleSpinBox::up-button {{
    subcontrol-origin: border; subcontrol-position: top right;
    width: 20px; border: none; background: transparent; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{
    subcontrol-origin: border; subcontrol-position: bottom right;
    width: 20px; border: none; background: transparent; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
    image: url({chev_up}); width: 11px; height: 11px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
    image: url({chev_down}); width: 11px; height: 11px; }}
QComboBox QAbstractItemView {{ background-color: {card}; color: {text};
    border: 1px solid {border}; border-radius: {rc}px; padding: 4px;
    selection-background-color: {accent_soft}; outline: none; }}
QCheckBox, QRadioButton {{ color: {text}; spacing: 8px; background: transparent; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 16px; height: 16px;
    border: 1px solid {border}; border-radius: 4px; background-color: {card}; }}
QRadioButton::indicator {{ border-radius: 8px; }}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {{
    background-color: {accent}; border-color: {accent};
    image: url({check_svg}); }}
QCheckBox::indicator:hover, QRadioButton::indicator:hover {{
    border-color: {accent_text}; }}
QCheckBox:disabled, QRadioButton:disabled {{ color: {faint}; }}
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
QTableWidget::item:selected {{ background-color: {accent_soft}; color: {text};
    border: 1px solid {accent}; }}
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
    border-radius: 5px; color: {muted}; }}
QMenuBar::item:hover {{ color: {text}; }}
QMenuBar::item:selected, QMenuBar::item:pressed {{
    background-color: {hover}; color: {text}; }}
QMenu {{ background-color: {card}; border: 1px solid {border};
    border-radius: 8px; padding: 5px; color: {text}; font-size: {sec}px; }}
QMenu::item {{ padding: 6px 28px 6px 26px; border-radius: 5px;
    background: transparent; color: {text}; }}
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
QFrame#dropZone, QLabel#dropZone {{ background-color: transparent;
    border: 1.5px dashed {border}; border-radius: {rk}px; }}
QFrame#dropZone:hover, QLabel#dropZone:hover {{ border-color: {accent}; background-color: {accent_soft}; }}
QFrame#readyBox {{ background-color: {card}; border: 1px solid {border};
    border-radius: {rk}px; }}
QLabel#successText {{ color: {teal}; background: transparent; }}
QLabel#warningText {{ color: {amber}; background: transparent; }}
QLabel#errorText {{ color: {danger}; background: transparent; }}

/* ---- Whole-product polish layer (2026-12-16) ----
   Layered depth, named surfaces, and designed states for every screen:
   home, wizard, media, script, voice, editor, inspector, agent, export,
   settings, dialogs. Flat fills, tokens only, no gradients/glows. */

/* Page bodies sit on surface; cards raise above it */
QWidget#pageRoot {{ background-color: {surface}; }}
QScrollArea, QScrollArea > QWidget,
QAbstractScrollArea > QWidget#qt_scrollarea_viewport {{
    background: transparent; border: none; }}
QFrame#panelCard, QFrame#scriptMetric, QFrame#summaryCard,
QFrame#railCard, QWidget#compareDrawer {{
    background-color: {card}; border: 1px solid {border};
    border-radius: {rk}px; }}
QFrame#panelCard:hover, QFrame#scriptMetric:hover {{
    border-color: {border_strong}; }}
QGroupBox {{ background-color: {card}; border: 1px solid {border};
    border-radius: {rk}px; margin-top: 14px; padding: 14px 12px 12px 12px;
    font-weight: 700; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 4px;
    color: {muted}; font-size: {label}px; letter-spacing: 1px; }}

/* Named labels used across screens */
QLabel#sectionTitle {{ font-size: {TYPE['panel_title']}px; font-weight: 700;
    background: transparent; }}
QLabel#secondary, QLabel#sub, QLabel#railSub, QLabel#summaryMeta,
QLabel#tinyLabel, QLabel#foot {{ color: {muted}; font-size: {sec}px;
    background: transparent; }}
QLabel#metricLabel {{ color: {faint}; font-size: {label}px; font-weight: 700;
    letter-spacing: 1px; background: transparent; }}
QLabel#metricValue {{ font-size: 19px; font-weight: 700;
    background: transparent; }}
QLabel#summaryName, QLabel#summaryTitle {{ font-size: 15px; font-weight: 700;
    background: transparent; }}
QLabel#projName {{ font-weight: 700; background: transparent; }}
QLabel#dropTitle {{ font-size: {TYPE['panel_title']}px; font-weight: 700;
    background: transparent; }}
QLabel#tagline, QLabel#studio {{ color: {muted}; background: transparent; }}
QLabel#title {{ font-size: 17px; font-weight: 700; background: transparent; }}
QLabel#pill, QLabel#formatBadge, QLabel#saveBadge, QLabel#comingSoonBadge,
QLabel#scriptMode {{
    font-size: 11px; font-weight: 600; padding: 2px 8px;
    border-radius: 999px; border: 1px solid {border};
    color: {muted}; background-color: {card}; }}
QLabel#saveBadge {{ color: {teal}; border-color: {teal};
    background-color: {teal_soft}; }}
QLabel#comingSoonBadge {{ color: {amber}; border-color: {amber};
    background-color: {amber_soft}; }}
QLabel#scriptMode {{ color: {accent_text}; border-color: {accent};
    background-color: {accent_soft}; }}

/* Tool buttons / toolbars / docks (transport, timeline toolbar) */
QToolBar {{ background-color: {panel}; border: none;
    border-bottom: 1px solid {border}; spacing: 4px; padding: 4px 8px; }}
QToolButton {{ background-color: transparent; color: {muted};
    border: 1px solid transparent; border-radius: {rc}px;
    padding: 6px 8px; font-weight: 600; }}
QToolButton:hover {{ background-color: {hover}; color: {text};
    border-color: {border}; }}
QToolButton:pressed, QToolButton:checked {{ background-color: {accent_soft};
    color: {text}; border-color: {accent}; }}
QToolButton:disabled {{ color: {faint}; }}
QDockWidget {{ color: {text}; font-weight: 700; }}
QDockWidget::title {{ background-color: {panel}; padding: 8px 12px;
    border-bottom: 1px solid {border}; text-align: left; }}

/* Stage rail + activity (pipeline navigation, jobs) */
QWidget#stageRail {{ background-color: {panel};
    border-right: 1px solid {border}; }}
QWidget#stageRailItem {{ background: transparent; border-radius: 8px; }}
QWidget#stageRailItem:hover {{ background-color: {hover}; }}
QFrame#activityItem {{ background-color: {card};
    border: 1px solid {border}; border-radius: 8px; }}
QFrame#activityItem:hover {{ border-color: {border_strong}; }}

/* Media bin / asset cards / preview wells */
QWidget#previewBox, QFrame#previewBox {{ background-color: {inset};
    border: 1px solid {border}; border-radius: {rk}px; }}
QListWidget#mediaGrid::item, QListWidget#assetGrid::item {{
    background-color: {card}; border: 1px solid {border};
    border-radius: {rk}px; margin: 4px; padding: 6px; }}
QListWidget#mediaGrid::item:hover, QListWidget#assetGrid::item:hover {{
    border-color: {accent}; background-color: {raised}; }}
QListWidget#mediaGrid::item:selected, QListWidget#assetGrid::item:selected {{
    border: 2px solid {accent}; background-color: {accent_soft}; }}

/* Inspector: dense aligned rows, section rhythm */
QTabWidget#inspectorTabs::pane, QTabWidget#workspaceTabs::pane,
QTabWidget#sequenceTabs::pane {{ border: none; background: transparent;
    top: 0; }}
QWidget#rightPanel, QWidget#inspectorPanel {{ background-color: {panel};
    border-left: 1px solid {border}; }}
QLabel#inspectorName {{ font-size: 15px; font-weight: 700;
    background: transparent; }}

/* Agent dock: chat + plan diff cards + skill chips */
QFrame#agentBubbleUser {{ background-color: {accent_soft};
    border: 1px solid {accent}; border-radius: {rk}px; }}
QFrame#agentBubbleAgent {{ background-color: {card};
    border: 1px solid {border}; border-radius: {rk}px; }}
QFrame#planCard, QFrame#diffCard {{ background-color: {card};
    border: 1px solid {border}; border-left: 3px solid {accent};
    border-radius: 8px; }}
QLabel#skillChip {{ font-size: 11px; font-weight: 600; padding: 2px 8px;
    border-radius: 999px; color: {accent_text};
    background-color: {accent_soft}; border: 1px solid {accent}; }}
QPushButton#topAgentBtn {{ background-color: {accent_soft};
    border: 1px solid {accent}; color: {text}; }}
QPushButton#topAgentBtn:hover {{ background-color: {accent_soft2}; }}
QPushButton#topExportBtn {{ background: {grad}; border: none;
    color: {on_accent}; font-weight: 700; }}
QPushButton#topExportBtn:hover {{ background: {accent_hi}; border: none; }}

/* Wizard choice cards + export presets: selectable, obvious state */
QPushButton#choiceCard, QPushButton#presetCard, QPushButton#aspectCard {{
    background-color: {card}; border: 1px solid {border};
    border-radius: {rk}px; text-align: left; padding: 12px; }}
QPushButton#choiceCard:hover, QPushButton#presetCard:hover,
QPushButton#aspectCard:hover {{ background-color: {raised};
    border-color: {border_strong}; }}
QPushButton#choiceCard:checked, QPushButton#presetCard:checked,
QPushButton#aspectCard:checked {{ background-color: {accent_soft};
    border: 2px solid {accent}; color: {text}; }}
QPushButton#choiceCard:focus, QPushButton#presetCard:focus,
QPushButton#aspectCard:focus {{ border: 2px solid {accent_text}; }}

/* Toasts / status / progress */
QFrame#toast, QFrame#toastSuccess, QFrame#toastWarning, QFrame#toastError {{
    background-color: {raised}; border: 1px solid {border_strong};
    border-radius: {rk}px; }}
QFrame#toastSuccess {{ border-left: 3px solid {teal}; }}
QFrame#toastWarning {{ border-left: 3px solid {amber}; }}
QFrame#toastError {{ border-left: 3px solid {danger}; }}
QProgressBar#jobProgress {{ height: 6px; border: none;
    background-color: {inset}; border-radius: 3px; }}
QProgressBar#jobProgress::chunk {{ background-color: {teal};
    border-radius: 3px; }}
QLabel#saveStatus {{ color: {teal}; font-size: {sec}px;
    background: transparent; }}

/* Tables/trees: pro data density */
QTableWidget, QTableView, QTreeView {{ background-color: {panel};
    alternate-background-color: {card}; gridline-color: {border};
    selection-background-color: {accent_soft}; selection-color: {text}; }}
QTableWidget::item, QTableView::item {{ padding: 5px 8px; border: none; }}
QHeaderView {{ background-color: {panel}; }}
QHeaderView::section:hover {{ color: {text}; }}
QTreeWidget::branch {{ background: transparent; }}

/* Dialog button box + message box */
QDialogButtonBox QPushButton {{ min-width: 96px; padding: 8px 16px; }}
QMessageBox QLabel {{ background: transparent; }}

/* Focus visibility everywhere interactive (Hallmark floor) */
QToolButton:focus, QListWidget:focus, QTreeWidget:focus,
QTableWidget:focus, QTabBar:focus {{ border: 1px solid {accent_text}; }}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {{
    border: 1px solid {accent}; background-color: {inset}; }}
QLineEdit::placeholder, QTextEdit::placeholder {{ color: {faint}; }}

/* Checked toggle/segmented states read instantly */
QPushButton:checked {{ background-color: {accent_soft};
    border-color: {accent}; color: {text}; }}
QPushButton#segBtn:checked {{ background-color: {accent_soft2}; }}

QWidget#activityPanel {{ background-color: {panel}; border: none;
    border-left: 1px solid {border}; border-radius: 0; }}
QLabel#activityTitle {{ font-size: {sec}px; font-weight: 600;
    background: transparent; }}
QPushButton#cancelJob {{ background: transparent; border: none;
    color: {muted}; font-size: 11px; padding: 0; }}
QPushButton#cancelJob:hover {{ color: {danger};
    background-color: {danger_soft}; }}
QLabel#comingSoonBadge {{ padding: 8px 10px; border-radius: 8px;
    font-weight: 600; }}

QSpinBox, QDoubleSpinBox {{ padding-right: 26px; }}
QTabBar {{ background: transparent; border: none; }}
QTabWidget::pane {{ border-top: 1px solid {border}; }}
"""
