"""Launcher / home screen (PySide6). Drop-in replacement for ui/components/home_view.py.

Signals kept from the old HomeView:
    newProjectClicked(), openProjectClicked(), settingsClicked(), projectSelected(str)
New signals:
    themeChanged(str), filesDropped(list), commandPaletteRequested(), diagnosticsRequested()
All colors come from THEMES below. No widget sets its own colors.
"""
import json
import os
import sys
import time
import zlib
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal, QByteArray, QPointF, QRectF, QStandardPaths, QUrl
from PySide6.QtGui import (QColor, QDesktopServices, QIcon, QLinearGradient, QPainter,
                           QPainterPath, QPixmap, QRadialGradient)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QFileDialog, QFrame, QGraphicsDropShadowEffect, QHBoxLayout,
                               QLabel, QLineEdit, QMenu, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

_ASSETS = Path(__file__).resolve().parent.parent / "assets"
LOGO_PATH = _ASSETS / "logo.png"

# ----------------------------------------------------------------- tokens
from ui.theme.tokens import get_tokens as _tokens

def _home_theme(name):
    t = _tokens(name)
    return dict(bg=t["background"], panel=t["panel"], card=t["card"],
                cardh=t["card_hover"], line=t["border"], text=t["text"],
                muted=t["muted"], accent=t["accent"], accent2=t["teal"],
                ok=t["success"], warn=t["warning"], danger=t["danger"],
                accenthi=t["accent_hi"], accentlo=t["accent_lo"], onaccent=t["on_accent"],
                glow=(124, 92, 255, 56))

THEMES = {"dark": _home_theme("dark"), "light": _home_theme("light")}

QSS = """
#homeRoot, #strip, #leftPanel, #rightPanel, #recentHost, #homeFooter, #bodyHost { background: transparent; }
#homeRoot { background: @bg; }
#strip { background: @bg; }
#homeBody { background: @bg; border: 1px solid @line; border-radius: 12px; }
#recentPanel { background: @panel; border-right: 1px solid @line;
    border-top-left-radius: 12px; border-bottom-left-radius: 12px; }
#leftPanel { background: @panel; border-left: 1px solid @line;
    border-top-right-radius: 12px; border-bottom-right-radius: 12px; }
#rightPanel { background: @panel; }
#homeFooter { background: @bg; }
QLabel { background: transparent; color: @text; }
QLabel#muted, QLabel#tagline, QLabel#sub, QLabel#edited, QLabel#foot, QLabel#studio { color: @muted; }
QLabel#studio { font-size: 12px; }
QLabel#brand { font-size: 17px; font-weight: 700; }
QLabel#title { font-size: 30px; font-weight: 700; }
QLabel#sub { font-size: 14px; }
QLabel#section { font-size: 15px; font-weight: 700; }
QLabel#cardTitle { font-size: 14px; font-weight: 700; }
QLabel#cardSub { font-size: 12px; color: @muted; }
QLabel#projName { font-size: 14px; font-weight: 700; }
QLabel#openHint { color: @muted; font-size: 13px; }
QPushButton#deleteBtn { background: transparent; border: none; padding: 0; }
QPushButton#deleteBtn:hover { background: @cardh; border-radius: 6px; }
QLabel#kbd { border: 1px solid @line; border-radius: 6px; padding: 2px 6px; font-size: 10px; color: @muted; }
QLabel#chip { border: 1px solid @line; border-radius: 10px; padding: 2px 9px; font-size: 11px; color: @muted; min-height: 16px; }
QLabel#chip[variant="warn"] { color: @warn; border-color: @warn; }
QLabel#chip[variant="info"] { color: @accent2; border-color: @accent2; }
QLabel#chip[variant="ok"] { color: @ok; border-color: @ok; }
QLabel#chip[variant="bad"] { color: @danger; border-color: @danger; }
QFrame#typeCard, QFrame#projRow { background: @card; border: 1px solid @line; border-radius: 14px; }
QFrame#projRow { border-radius: 14px; }
QFrame#ready { background: @card; border: 1px solid @line; border-radius: 10px; }
QFrame#typeCard:hover, QFrame#projRow:hover { background: @cardh; border-color: @accent; }
QFrame#typeCard:focus, QFrame#projRow:focus { border-color: @accent2; }
QFrame#typeCard[selected="true"] { border: 2px solid @accent; }
QFrame#drop { background: @card; border: 1px dashed @line; border-radius: 10px; }
QFrame#drop:hover { background: @cardh; border-color: @accent; }
QFrame#drop[drag="true"] { background: @cardh; border-color: @accent; }
QLabel#dropTitle { color: @text; font-size: 12px; font-weight: 600; }
QLabel#dropHint { color: @muted; font-size: 10px; }
QPushButton#dropBrowse { color: @text; background: @panel; border: 1px solid @line;
    border-radius: 6px; padding: 6px 12px; font-size: 11px; }
QPushButton#dropBrowse:hover { border-color: @accent; color: @accent; }
QFrame#shortcutCard { background: @card; border: 1px solid @line; border-radius: 8px; }
QLabel#shortcutTitle { color: @muted; font-size: 9px; font-weight: 700; letter-spacing: 1.2px; }
QLabel#shortcutKey { color: @muted; font-size: 10px; font-family: Consolas, monospace; }
QLabel#shortcutText { color: @text; font-size: 11px; }
QLabel#stripBrand { color: @text; font-size: 12px; font-weight: 700; }
QLabel#stripTag { color: @muted; font-size: 8px; letter-spacing: 1.0px; }
QFrame#drop[drag="true"] { border-color: @accent; background: @cardh; }
QLabel#dropText { color: @muted; font-size: 14px; }
QPushButton { font-size: 14px; }
QPushButton#primary { color: @onaccent; font-weight: 700; border: none; border-radius: 12px; padding: 0 18px;
    background: @accentlo; min-height: 40px; }
QPushButton#primary:hover { background: @accent; }
QPushButton#secondary { color: @text; font-weight: 600; background: @card; border: 1px solid @line;
    border-radius: 8px; padding: 0 18px; min-height: 36px; font-size: 13px; }
QPushButton#secondary:hover { background: @cardh; }
QPushButton#link { color: @muted; border: none; background: transparent; padding: 4px 2px; font-size: 13px; }
QPushButton#link:hover { color: @text; }
QPushButton#toggle { color: @muted; background: transparent; border: 1px solid @line; border-radius: 8px;
    padding: 0 8px; font-size: 12px; }
QPushButton#toggle:hover { color: @text; border-color: @accent; }
QPushButton#fix { color: @accent2; border: none; background: transparent; font-size: 13px; padding: 2px 4px; }
QPushButton:focus { border: 2px solid @accent2; }
QLineEdit#search { background: @card; border: 1px solid @line; border-radius: 10px; padding: 0 12px; color: @text; font-size: 13px; }
QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { background: transparent; width: 8px; }
QScrollBar::handle:vertical { background: @line; border-radius: 4px; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QPushButton#viewToggle { color: @muted; background: @card; border: 1px solid @line;
    border-radius: 8px; padding: 0 10px; font-size: 12px; min-height: 37px; }
QPushButton#viewToggle:checked { color: @text; border-color: @accent; background: @cardh; }
QFrame#projCard { background: @card; border: 1px solid @line; border-radius: 14px; }
QFrame#projCard:hover { background: @cardh; border-color: @accent; }
QLabel#formatLabel { color: @muted; font-size: 11px; font-weight: 700; letter-spacing: 1.0px; }
"""


def build_qss(theme):
    t = THEMES[theme]
    out = QSS
    for key in sorted((k for k in t if k != "glow"), key=len, reverse=True):
        out = out.replace("@" + key, t[key])
    return out


# ------------------------------------------------------------------ icons
_SVG = {
    "bolt": '<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>',
    "video": '<rect x="2" y="4" width="20" height="16" rx="3"/><path d="m10 9 5 3-5 3z"/>',
    "grid": '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 12h18M12 3v18"/>',
    "phone": '<rect x="7" y="2" width="10" height="20" rx="2"/><path d="M11 18h2"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "sliders": '<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
    "mic": '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
    "help": '<circle cx="12" cy="12" r="9"/><path d="M9.1 9a3 3 0 0 1 5.8 1c0 2-3 2.5-3 4.5M12 17.5h0"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    "moon": '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
    "trash": '<path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v5M14 11v5"/>',
}


def icon_pixmap(name, color, size=20):
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="%s" '
           'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">%s</svg>') % (color, _SVG[name])
    scale = 2
    pm = QPixmap(size * scale, size * scale)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    QSvgRenderer(QByteArray(svg.encode())).render(p)
    p.end()
    pm.setDevicePixelRatio(scale)
    return pm


def icon(name, color, size=20):
    return QIcon(icon_pixmap(name, color, size))


# ------------------------------------------------------------ recent list
def _recent_candidates():
    bases = []
    for location in (QStandardPaths.AppDataLocation, QStandardPaths.AppLocalDataLocation):
        base = QStandardPaths.writableLocation(location)
        if base:
            bases.append(base)
    bases.extend([
        os.path.join(os.path.expanduser("~"), ".anime_ai_studio"),
        os.path.join(str(Path(__file__).resolve().parents[2]), ".anime_ai_studio"),
    ])
    candidates = []
    for base in bases:
        path = os.path.join(base, "recent_projects.json")
        if path not in candidates:
            candidates.append(path)
    return candidates


def _recent_file():
    """Primary recent-project file. Writes fall back through _write_paths."""
    return _recent_candidates()[0]


def _read_paths():
    newest = None
    for candidate in _recent_candidates():
        try:
            with open(candidate, "r", encoding="utf-8") as f:
                paths = [p for p in json.load(f) if isinstance(p, str)]
            mtime = os.path.getmtime(candidate)
            if newest is None or mtime > newest[0]:
                newest = (mtime, paths)
        except Exception:
            continue
    if newest is None:
        return []
    seen = set()
    result = []
    for path in newest[1]:
        if path not in seen:
            seen.add(path)
            result.append(path)
    return result


def _write_paths(paths):
    payload = json.dumps(paths[:30], ensure_ascii=False)
    for candidate in _recent_candidates():
        try:
            os.makedirs(os.path.dirname(candidate), exist_ok=True)
            temp = candidate + ".tmp"
            with open(temp, "w", encoding="utf-8") as f:
                f.write(payload)
            os.replace(temp, candidate)
            return True
        except Exception:
            continue
    return False


def recent_projects():
    """Recent project paths, most recent first."""
    return _read_paths()


def add_recent(path):
    path = os.path.abspath(path)
    paths = [p for p in _read_paths() if p != path]
    paths.insert(0, path)
    return _write_paths(paths)


def remove_recent(path):
    paths = [p for p in _read_paths() if p != os.path.abspath(path)]
    return _write_paths(paths)


def rel_time(ts):
    d = max(0, time.time() - ts)
    if d < 60:
        return "just now"
    if d < 3600:
        n = int(d // 60)
        return "%d minute%s ago" % (n, "" if n == 1 else "s")
    if d < 86400:
        n = int(d // 3600)
        return "%d hour%s ago" % (n, "" if n == 1 else "s")
    if d < 172800:
        return "yesterday"
    if d < 86400 * 30:
        return "%d days ago" % int(d // 86400)
    return time.strftime("%b %d, %Y", time.localtime(ts))


def describe_project(path):
    """Read real data from a project file. Only fields that exist are returned."""
    info = {"path": path, "exists": os.path.isfile(path), "name": None, "edited": None,
            "type": None, "thumb": None, "status": None}
    if not info["exists"]:
        info["name"] = os.path.basename(os.path.dirname(path)) or os.path.basename(path)
        return info
    info["edited"] = os.path.getmtime(path)
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        info["name"] = os.path.splitext(os.path.basename(path))[0]
        info["status"] = ("bad", "Unreadable file")
        return info
    settings = data.get("settings") if isinstance(data.get("settings"), dict) else {}
    name = data.get("name") or ""
    info["name"] = name if name and name != "unnamed" else "Untitled project"
    info["is_default"] = name.strip().lower() in ("", "unnamed")
    source_type = data.get("source_type")
    info["type"] = data.get("project_type") or settings.get("project_type") or (
        "video" if source_type == "anime" else source_type)
    segments = data.get("segments") if isinstance(data.get("segments"), list) else []
    info["has_content"] = bool(data.get("source_files")) or bool(segments)
    if not segments:
        info["status"] = ("warn", "No media")
    elif not any(seg.get("narration") for seg in segments if isinstance(seg, dict)):
        info["status"] = ("warn", "Script needed")
    elif any(not (seg.get("audio") or {}).get("file")
             for seg in segments if isinstance(seg, dict)):
        info["status"] = ("info", "Voice pending")
    else:
        info["status"] = ("ok", "Ready")
    thumb = data.get("selected_thumbnail") or data.get("thumbnail")
    if isinstance(thumb, str):
        thumb = thumb if os.path.isabs(thumb) else os.path.join(os.path.dirname(path), thumb)
        info["thumb"] = thumb if os.path.isfile(thumb) else None
    if not info.get("thumb"):
        for segment in segments:
            visual = segment.get("visual") if isinstance(segment, dict) else None
            candidate = (visual or {}).get("file") if isinstance(visual, dict) else ""
            if not candidate:
                continue
            if not os.path.isabs(candidate):
                candidate = os.path.join(os.path.dirname(path), candidate)
            if os.path.splitext(candidate)[1].lower() in (
                    ".png", ".jpg", ".jpeg", ".webp", ".bmp"):
                if os.path.isfile(candidate):
                    info["thumb"] = candidate
                    break
    return info


# ---------------------------------------------------------------- widgets
class GlowPanel(QWidget):
    """Left panel with a soft radial glow from the top-left corner (no hard edge)."""
    def __init__(self, theme="dark"):
        super().__init__()
        self.setObjectName("leftPanel")
        self.theme = theme

    def paintEvent(self, _):
        t = THEMES[self.theme]
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(t["panel"]))


class HairlineEmptyState(QWidget):
    """Quiet 1px isometric line figure (Hairline principle, drawn natively
    in Qt - no copied assets): an empty timeline in isometric projection.
    Lines shift a few px toward the cursor; static under reduced motion
    is unnecessary as movement is pointer-driven only."""

    def __init__(self, theme="dark", parent=None):
        super().__init__(parent)
        self.theme = theme
        self._off = QPointF(0, 0)
        self.setFixedHeight(120)
        self.setMouseTracking(True)

    def mouseMoveEvent(self, e):
        c = self.rect().center()
        self._off = QPointF((e.position().x() - c.x()) / max(self.width(), 1) * 6,
                            (e.position().y() - c.y()) / max(self.height(), 1) * 4)
        self.update()

    def leaveEvent(self, _):
        self._off = QPointF(0, 0)
        self.update()

    def paintEvent(self, _):
        t = THEMES[self.theme]
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cx, cy = self.width() / 2, self.height() / 2
        # isometric axes: x right-down, y left-down, z up
        def pt(x, y, z=0):
            return QPointF(cx + (x - y) * 0.866 + self._off.x() * (z / 18.0),
                           cy + (x + y) * 0.5 - z + self._off.y() * (z / 18.0))
        def line(a, b, color, w=1.0):
            pen = p.pen(); pen.setColor(QColor(color)); pen.setWidthF(w)
            p.setPen(pen); p.drawLine(a, b)
        # timeline slab: 3 tracks
        for i, col in enumerate((t["accent"], t["accent2"], t["warn"])):
            y0 = -34 + i * 26
            corners = [pt(-78, y0), pt(78, y0), pt(78, y0 + 18), pt(-78, y0 + 18)]
            for a, b in zip(corners, corners[1:] + corners[:1]):
                line(a, b, t["line"])
            # clip blocks on the track
            for x0, x1 in ((-66, -18), (-8, 34), (44, 68)):
                c = [pt(x0, y0 + 3, 6), pt(x1, y0 + 3, 6),
                     pt(x1, y0 + 15, 6), pt(x0, y0 + 15, 6)]
                for a, b in zip(c, c[1:] + c[:1]):
                    line(a, b, col)
                line(pt(x0, y0 + 3), pt(x0, y0 + 3, 6), col)
        # playhead
        line(pt(6, -44, 26), pt(6, 52, 0), t["accent"], 1.4)
        line(pt(0, -44, 26), pt(12, -44, 26), t["accent"], 1.4)
        p.end()


class ClickFrame(QFrame):
    clicked = Signal()

    def __init__(self, name):
        super().__init__()
        self.setObjectName(name)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit()
        else:
            super().keyPressEvent(e)


def _ghost(label):
    label.setAttribute(Qt.WA_TransparentForMouseEvents)
    return label


def _repolish(w):
    w.style().unpolish(w)
    w.style().polish(w)


class TypeCard(ClickFrame):
    def __init__(self, key, icon_name, title, subtitle):
        super().__init__("typeCard")
        self.key, self.icon_name = key, icon_name
        self.setFixedHeight(92)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 24, 14, 12)
        lay.setSpacing(0)
        self.ic = _ghost(QLabel())
        self.ic.setFixedHeight(22)
        self.t = _ghost(QLabel(title))
        self.t.setObjectName("cardTitle")
        self.s = _ghost(QLabel(subtitle))
        self.s.setObjectName("cardSub")
        self.s.setWordWrap(True)
        lay.addWidget(self.ic)
        lay.addSpacing(12)
        lay.addWidget(self.t)
        lay.addSpacing(4)
        lay.addWidget(self.s)
        lay.addStretch()

    def set_selected(self, on):
        self.setProperty("selected", "true" if on else "false")
        _repolish(self)

    def retint(self, color):
        self.ic.setPixmap(icon_pixmap(self.icon_name, color, 22))


class ProjectRow(ClickFrame):
    openRequested = Signal(str)
    removeRequested = Signal(str)
    deleteRequested = Signal(str)

    def __init__(self, info):
        super().__init__("projRow")
        self.info = info
        self.setFixedHeight(96)
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 16, 16, 16)
        row.setSpacing(16)
        th = _ghost(QLabel())
        th.setFixedSize(112, 64)
        th.setPixmap(self._thumb(info))
        row.addWidget(th)
        col = QVBoxLayout()
        col.setSpacing(2)
        name = _ghost(QLabel(info["name"] or "Untitled project"))
        name.setObjectName("projName")
        col.addWidget(name)
        ed = _ghost(QLabel(""))
        if info["exists"] and info["edited"]:
            ed.setText("Edited " + rel_time(info["edited"]))
        ed.setObjectName("edited")
        ed.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        chips = QHBoxLayout()
        chips.setSpacing(6)
        if not info["exists"]:
            chips.addWidget(self._chip("File not found", "bad"))
        else:
            if info["type"]:
                chips.addWidget(self._chip(str(info["type"]).title()))
            if info["status"]:
                chips.addWidget(self._chip(info["status"][1], info["status"][0]))
        chips.addStretch()
        col.addLayout(chips)
        row.addLayout(col, 1)
        row.addWidget(ed)
        self.hint = _ghost(QLabel("Open"))
        self.hint.setObjectName("openHint")
        self.hint.setVisible(False)
        row.addWidget(self.hint)
        self._trash_icon = icon("trash", THEMES["dark"]["danger"], 15)
        self.btn_delete = QPushButton()
        self.btn_delete.setObjectName("deleteBtn")
        self.btn_delete.setFixedSize(28, 28)
        self.btn_delete.setCursor(Qt.PointingHandCursor)
        self.btn_delete.setFocusPolicy(Qt.NoFocus)
        self.btn_delete.setIcon(QIcon())
        self.btn_delete.setToolTip("Remove from recent projects (file stays on disk)")
        self.btn_delete.clicked.connect(lambda: self.deleteRequested.emit(info["path"]))
        row.addWidget(self.btn_delete)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.clicked.connect(lambda: self.openRequested.emit(info["path"]))

    @staticmethod
    def _chip(text, variant=""):
        c = _ghost(QLabel(text))
        c.setObjectName("chip")
        c.setProperty("variant", variant)
        return c

    @staticmethod
    def _thumb(info):
        w, h = 96, 58
        pm = QPixmap(w, h)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, w, h), 9, 9)
        p.setClipPath(path)
        src = QPixmap(info["thumb"]) if info.get("thumb") else QPixmap()
        if not src.isNull():
            p.drawPixmap(0, 0, src.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation))
        else:
            t = THEMES["dark"]
            pairs = [(t["accent"], t["accent2"]), (t["danger"], t["warn"]), (t["ok"], t["accent"]), (t["accent"], t["danger"])]
            c1, c2 = pairs[zlib.crc32((info["name"] or "").encode()) % len(pairs)]
            g = QLinearGradient(0, 0, w, h)
            g.setColorAt(0, QColor(c1))
            g.setColorAt(1, QColor(c2))
            p.fillRect(0, 0, w, h, g)
        p.end()
        return pm

    def enterEvent(self, e):
        self.hint.setVisible(self.info["exists"])
        self.btn_delete.setIcon(self._trash_icon)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.hint.setVisible(False)
        self.btn_delete.setIcon(QIcon())
        super().leaveEvent(e)

    def _menu(self, pos):
        m = QMenu(self)
        a_open = m.addAction("Open")
        a_open.setEnabled(self.info["exists"])
        a_show = m.addAction("Show in folder")
        a_rm = m.addAction("Remove from list")
        chosen = m.exec(self.mapToGlobal(pos))
        if chosen == a_open:
            self.openRequested.emit(self.info["path"])
        elif chosen == a_show:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(self.info["path"])))
        elif chosen == a_rm:
            self.removeRequested.emit(self.info["path"])


class ProjectCard(ClickFrame):
    """Grid-view recent project card (same data/actions as ProjectRow)."""
    openRequested = Signal(str)
    removeRequested = Signal(str)

    def __init__(self, info):
        super().__init__("projCard")
        self.info = info
        self.setFixedHeight(168)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(6)
        th = _ghost(QLabel())
        th.setFixedHeight(72)
        th.setAlignment(Qt.AlignCenter)
        th.setPixmap(ProjectRow._thumb(info).scaled(
            220, 72, Qt.KeepAspectRatioByExpanding,
            Qt.SmoothTransformation))
        lay.addWidget(th)
        name = _ghost(QLabel(info["name"] or "Untitled project"))
        name.setObjectName("projName")
        name.setWordWrap(True)
        lay.addWidget(name)
        meta = []
        if info.get("type"):
            meta.append(str(info["type"]).title())
        if info.get("status"):
            meta.append(info["status"][1])
        if info.get("exists") and info.get("edited"):
            meta.append("Edited " + rel_time(info["edited"]))
        sub = _ghost(QLabel(" - ".join(meta)))
        sub.setObjectName("edited")
        sub.setWordWrap(True)
        lay.addWidget(sub)
        lay.addStretch()
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.clicked.connect(lambda: self.openRequested.emit(info["path"]))

    def _menu(self, pos):
        m = QMenu(self)
        a_open = m.addAction("Open")
        a_open.setEnabled(self.info["exists"])
        a_show = m.addAction("Show in folder")
        a_rm = m.addAction("Remove from list")
        chosen = m.exec(self.mapToGlobal(pos))
        if chosen == a_open:
            self.openRequested.emit(self.info["path"])
        elif chosen == a_show:
            QDesktopServices.openUrl(
                QUrl.fromLocalFile(os.path.dirname(self.info["path"])))
        elif chosen == a_rm:
            self.removeRequested.emit(self.info["path"])


class DropZone(QFrame):
    filesDropped = Signal(list)
    browseRequested = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("drop")
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumHeight(88)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(12)
        self.ic = QLabel()
        self.ic.setFixedSize(36, 36)
        self.ic.setAlignment(Qt.AlignCenter)
        self.ic.setPixmap(icon_pixmap("folder", THEMES["dark"]["muted"], 20))
        lay.addWidget(self.ic)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.title = _ghost(QLabel("Drop media here"))
        self.title.setObjectName("dropTitle")
        self.hint = _ghost(QLabel("Video, image sequence, PDF or folder"))
        self.hint.setObjectName("dropHint")
        col.addWidget(self.title)
        col.addWidget(self.hint)
        lay.addLayout(col, 1)
        self.browse = QPushButton("Browse files")
        self.browse.setObjectName("dropBrowse")
        self.browse.setCursor(Qt.PointingHandCursor)
        self.browse.clicked.connect(self.browseRequested)
        lay.addWidget(self.browse)

    def _set(self, on):
        self.setProperty("drag", "true" if on else "false")
        self.title.setText("Release to add media" if on else "Drop media here")
        _repolish(self)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.browseRequested.emit()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.browseRequested.emit()
        else:
            super().keyPressEvent(e)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self._set(True)

    def dragLeaveEvent(self, e):
        self._set(False)

    def dropEvent(self, e):
        self._set(False)
        files = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if files:
            self.filesDropped.emit(files)


# ------------------------------------------------------------------- view
class HomeView(QWidget):
    newProjectClicked = Signal()
    templateSelected = Signal(str)
    sampleProjectClicked = Signal()
    openProjectClicked = Signal()
    settingsClicked = Signal()
    voicesClicked = Signal()
    helpClicked = Signal()
    projectSelected = Signal(str)
    themeChanged = Signal(str)
    filesDropped = Signal(list)
    commandPaletteRequested = Signal()
    diagnosticsRequested = Signal()

    TYPES = [("video", "video", "Video recap", "Anime or footage"),
             ("comic", "grid", "Comic recap", "Manga, manhwa, webtoon"),
             ("explainer", "bolt", "Episode explainer",
              "Whole episode, explained"),
             ("shorts", "phone", "Shorts", "Vertical 9:16 clips")]

    def __init__(self, theme="dark", product_name="Anime AI Studio", tagline="AI recap studio",
                 version="v1.1.0", parent=None):
        super().__init__(parent)
        self.theme = theme if theme in THEMES else "dark"
        self.selected_type = "video"
        self.selected_aspect = "16:9"
        self.selected_mode = "auto_recap"
        try:
            from core.preferences import load_preferences
            self._recent_view = load_preferences().get(
                "recent_view", "list")
        except Exception:
            self._recent_view = "list"
        if self._recent_view not in ("list", "grid"):
            self._recent_view = "list"
        self._rows_data = []
        self._issues = None
        self._removed_recent = set()
        self.setObjectName("homeRoot")
        self.setAttribute(Qt.WA_StyledBackground, True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_strip())
        outer.addWidget(self._build_body(product_name, tagline), 1)
        outer.addWidget(self._build_footer(version))

        self.set_theme(self.theme)
        self.refresh_recent()

    # ---- building
    def _build_strip(self):

        strip = QFrame()

        strip.setObjectName("strip")

        strip.setFixedHeight(42)

        lay = QHBoxLayout(strip)

        lay.setContentsMargins(122, 0, 100, 0)

        studio = QLabel("Studio")

        studio.setObjectName("studio")

        lay.addWidget(studio)

        lay.addStretch()

        s = QLabel("Search commands")

        s.setObjectName("muted")

        k = QLabel("Ctrl K")

        k.setObjectName("kbd")

        lay.addWidget(s)

        lay.addWidget(k)

        lay.addSpacing(8)

        self.btn_theme = QPushButton()

        self.btn_theme.setObjectName("toggle")

        self.btn_theme.setCursor(Qt.PointingHandCursor)

        self.btn_theme.setFixedHeight(28)

        self.btn_theme.setMinimumWidth(56)

        self.btn_theme.setToolTip("Switch between Dark and Light theme")

        self.btn_theme.clicked.connect(self.toggle_theme)

        lay.addWidget(self.btn_theme)

        return strip



    def _build_body(self, product_name, tagline):

        host = QWidget()

        host.setObjectName("bodyHost")

        host_lay = QVBoxLayout(host)

        host_lay.setContentsMargins(50, 1, 50, 0)

        host_lay.setSpacing(0)

        card = QFrame()

        card.setObjectName("homeBody")

        card.setAttribute(Qt.WA_StyledBackground, True)

        lay = QHBoxLayout(card)

        lay.setContentsMargins(0, 0, 0, 0)

        lay.setSpacing(0)

        lay.addWidget(self._build_left(product_name, tagline), 604)

        lay.addWidget(self._build_right(), 575)

        host_lay.addWidget(card)

        return host



    def _build_footer(self, version):

        bar = QFrame()

        bar.setObjectName("homeFooter")

        bar.setFixedHeight(34)

        lay = QHBoxLayout(bar)

        lay.setContentsMargins(64, 0, 64, 0)

        v = QLabel(version)

        v.setObjectName("foot")

        r = QLabel("Ready")

        r.setObjectName("foot")

        hint = QLabel("Press Ctrl K for commands")

        hint.setObjectName("foot")

        lay.addWidget(v)

        lay.addSpacing(12)

        lay.addWidget(r)

        lay.addStretch()

        lay.addWidget(hint)

        return bar



    def _build_left(self, product_name, tagline):

        self.left = GlowPanel(self.theme)

        lay = QVBoxLayout(self.left)

        lay.setContentsMargins(40, 24, 44, 0)

        lay.setSpacing(0)



        brand = QHBoxLayout()

        brand.setSpacing(4)

        self.logo = QLabel()

        self.logo.setFixedSize(42, 42)

        self.logo.setAlignment(Qt.AlignCenter)

        self.logo.setStyleSheet("")  # tile painted in set_theme

        brand.addWidget(self.logo)

        names = QVBoxLayout()

        names.setSpacing(0)

        b = QLabel(product_name)

        b.setObjectName("brand")

        t = QLabel(tagline)

        t.setObjectName("tagline")

        names.addWidget(b)

        names.addWidget(t)

        brand.addLayout(names)

        brand.addStretch()

        lay.addLayout(brand)

        lay.addSpacing(14)



        title = QLabel('<div style="line-height:93%">Turn chapters and footage into finished recaps</div>')

        title.setObjectName("title")

        title.setWordWrap(True)

        lay.addWidget(title)

        lay.addSpacing(8)

        sub = QLabel("Pick what you\u2019re making, drop your files, and go straight to the workspace.")

        sub.setObjectName("sub")

        sub.setWordWrap(True)

        lay.addWidget(sub)

        lay.addSpacing(14)



        cards = QHBoxLayout()

        cards.setSpacing(12)

        self.cards = []

        for key, ic, ttl, st in self.TYPES:

            c = TypeCard(key, ic, ttl, st)

            c.clicked.connect(lambda k=key: self.select_type(k))

            self.cards.append(c)

            cards.addWidget(c)

        lay.addLayout(cards)

        lay.addSpacing(12)

        format_label = QLabel("FORMAT")

        format_label.setObjectName("formatLabel")

        lay.addWidget(format_label)

        lay.addSpacing(6)

        from ui.dialogs.shell_dialogs import build_aspect_row, build_mode_row

        aspect_row, self.aspect_cards = build_aspect_row(
            self.theme, self.selected_aspect, self.select_aspect,
            compact=True)

        lay.addWidget(aspect_row)

        lay.addSpacing(10)

        mode_label = QLabel("MODE")

        mode_label.setObjectName("formatLabel")

        lay.addWidget(mode_label)

        lay.addSpacing(6)

        mode_row, self.mode_cards = build_mode_row(
            self.theme, self.selected_mode, self.select_mode,
            compact=True)

        lay.addWidget(mode_row)

        lay.addSpacing(12)



        row = QHBoxLayout()

        row.setSpacing(12)

        self.btn_new = QPushButton("  New Project")

        self.btn_new.setObjectName("primary")

        self.btn_new.setCursor(Qt.PointingHandCursor)

        self.btn_new.setFixedHeight(48)

        self.btn_new.clicked.connect(self.newProjectClicked)


        self.btn_open = QPushButton("  Open Project")

        self.btn_open.setObjectName("secondary")

        self.btn_open.setCursor(Qt.PointingHandCursor)

        self.btn_open.setFixedHeight(48)

        self.btn_open.clicked.connect(self.openProjectClicked)

        row.addWidget(self.btn_new, 68)

        row.addWidget(self.btn_open, 32)

        lay.addLayout(row)

        lay.addSpacing(12)

        self.btn_sample = QPushButton("Try the 2-panel sample")

        self.btn_sample.setObjectName("secondary")

        self.btn_sample.setCursor(Qt.PointingHandCursor)

        self.btn_sample.setFixedHeight(32)

        self.btn_sample.setToolTip(

            "Open a ready-made comic project and take the guided tour")

        self.btn_sample.clicked.connect(self.sampleProjectClicked)

        lay.addWidget(self.btn_sample)

        lay.addSpacing(17)



        self.drop = DropZone()

        self.drop.setFixedHeight(54)

        self.drop.filesDropped.connect(self.filesDropped)

        lay.addWidget(self.drop)

        lay.addSpacing(18)



        links = QHBoxLayout()

        links.setSpacing(24)

        self.links = []

        for name, label, sig in (("sliders", "Settings and API keys", self.settingsClicked),

                                 ("mic", "Voices", self.voicesClicked),

                                 ("help", "Help", self.helpClicked)):

            b = QPushButton(label)

            b.setObjectName("link")

            b.setCursor(Qt.PointingHandCursor)

            b.setProperty("ic", name)

            if sig is not None:

                b.clicked.connect(sig)

            self.links.append(b)

            links.addWidget(b)

        links.addStretch()

        lay.addLayout(links)

        lay.addStretch()

        return self.left



    def _build_right(self):

        panel = QFrame()

        panel.setObjectName("rightPanel")

        lay = QVBoxLayout(panel)

        lay.setContentsMargins(36, 43, 39, 0)

        lay.setSpacing(0)

        head = QHBoxLayout()

        h = QLabel("Recent projects")

        h.setObjectName("section")

        head.addWidget(h)

        head.addStretch()

        self.btn_recent_list = QPushButton("List")

        self.btn_recent_list.setObjectName("viewToggle")

        self.btn_recent_list.setCheckable(True)

        self.btn_recent_list.setCursor(Qt.PointingHandCursor)

        self.btn_recent_list.setToolTip("Recent projects as a list")

        self.btn_recent_list.clicked.connect(
            lambda: self.set_recent_view("list"))

        head.addWidget(self.btn_recent_list)

        self.btn_recent_grid = QPushButton("Grid")

        self.btn_recent_grid.setObjectName("viewToggle")

        self.btn_recent_grid.setCheckable(True)

        self.btn_recent_grid.setCursor(Qt.PointingHandCursor)

        self.btn_recent_grid.setToolTip("Recent projects as cards")

        self.btn_recent_grid.clicked.connect(
            lambda: self.set_recent_view("grid"))

        head.addWidget(self.btn_recent_grid)

        self.search = QLineEdit()

        self.search.setObjectName("search")

        self.search.setPlaceholderText("Search")

        self.search.setFixedSize(146, 37)

        self.search.textChanged.connect(self._render_rows)

        head.addWidget(self.search)

        lay.addLayout(head)

        lay.addSpacing(13)



        templates_title = QLabel("Start from a template")

        templates_title.setObjectName("muted")

        lay.addWidget(templates_title)

        template_row = QHBoxLayout()

        template_row.setSpacing(8)

        from core.templates import TEMPLATES

        for key, data in TEMPLATES.items():

            button = QPushButton(data["label"])

            button.setObjectName("secondary")

            button.setCursor(Qt.PointingHandCursor)

            button.setToolTip(

                f"Create a {data['label'].lower()} project with preset format")

            button.clicked.connect(

                lambda checked=False, k=key: self.templateSelected.emit(k))

            template_row.addWidget(button)

        lay.addLayout(template_row)

        lay.addSpacing(16)



        self.scroll = QScrollArea()

        self.scroll.setWidgetResizable(True)

        self.scroll.setMinimumHeight(260)

        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        host = QWidget()

        host.setObjectName("recentHost")

        self.rows_layout = QVBoxLayout(host)

        self.rows_layout.setContentsMargins(0, 0, 0, 0)

        self.rows_layout.setSpacing(13)

        self.scroll.setWidget(host)

        lay.addWidget(self.scroll, 1)

        lay.addSpacing(18)



        self.ready = QFrame()

        self.ready.setObjectName("ready")

        self.ready.setFixedHeight(38)

        rl = QHBoxLayout(self.ready)

        rl.setContentsMargins(15, 0, 14, 0)

        self.ready_dot = QLabel("\u25cf")

        self.ready_text = QLabel("")

        self.ready_text.setObjectName("muted")

        self.btn_fix = QPushButton("Fix")

        self.btn_fix.setObjectName("fix")

        self.btn_fix.setCursor(Qt.PointingHandCursor)

        self.btn_fix.clicked.connect(self.diagnosticsRequested)

        rl.addWidget(self.ready_dot)

        rl.addWidget(self.ready_text, 1)

        rl.addWidget(self.btn_fix)

        self.ready.setVisible(False)

        lay.addWidget(self.ready)

        lay.addStretch()

        return panel



    # ---- behaviour
    def select_type(self, key):
        self.selected_type = key
        for c in self.cards:
            c.set_selected(c.key == key)
        if key == "shorts":
            self.select_aspect("9:16")
            self.select_mode("shorts", sync_type=False)
        elif self.selected_mode == "shorts":
            self.select_mode("auto_recap", sync_type=False)

    def select_aspect(self, aspect):
        self.selected_aspect = aspect
        cards = getattr(self, "aspect_cards", {})
        for key, card in cards.items():
            card.set_selected(key == aspect)

    def select_mode(self, mode, sync_type=True):
        self.selected_mode = mode
        cards = getattr(self, "mode_cards", {})
        for key, card in cards.items():
            card.set_selected(key == mode)
        if not sync_type:
            return
        if mode == "shorts":
            if self.selected_type != "shorts":
                self.select_type("shorts")
            self.select_aspect("9:16")
        elif self.selected_type == "shorts":
            self.select_type("video")

    def set_recent_view(self, view, persist=True):
        self._recent_view = "grid" if view == "grid" else "list"
        if hasattr(self, "btn_recent_grid"):
            self.btn_recent_grid.setChecked(self._recent_view == "grid")
            self.btn_recent_list.setChecked(self._recent_view == "list")
        if persist:
            try:
                from core.preferences import (load_preferences,
                                              save_preferences)
                prefs = load_preferences()
                prefs["recent_view"] = self._recent_view
                save_preferences(prefs)
            except Exception:
                pass
        self._render_rows()

    @property
    def recent_view(self):
        return self._recent_view

    def set_theme(self, theme):
        self.theme = theme if theme in THEMES else "dark"
        t = THEMES[self.theme]
        self.setStyleSheet(build_qss(self.theme))
        self.left.theme = self.theme
        self.left.update()
        pm = QPixmap(str(LOGO_PATH))
        if pm.isNull():
            # Fallback mark if the bundled asset is missing.
            pm = QPixmap(42, 42)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            g = QColor(THEMES[self.theme]["accent"])  # flat mark, no gradient
            path = QPainterPath()
            path.addRoundedRect(QRectF(0, 0, 42, 42), 12, 12)
            p.fillPath(path, g)
            p.drawPixmap(10, 10, icon_pixmap("bolt", THEMES[self.theme]["onaccent"], 22))
            p.end()
        else:
            pm = pm.scaled(26, 26, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.logo.setPixmap(pm)
        for c in self.cards:
            c.retint(t["accent2"])
            c.set_selected(c.key == self.selected_type)
        for card in getattr(self, "aspect_cards", {}).values():
            card.retint(self.theme)
            card.set_selected(card.aspect == self.selected_aspect)
        for card in getattr(self, "mode_cards", {}).values():
            card.retint(self.theme)
            card.set_selected(card.mode == self.selected_mode)
        if hasattr(self, "btn_recent_grid"):
            self.btn_recent_grid.setChecked(self._recent_view == "grid")
            self.btn_recent_list.setChecked(self._recent_view == "list")
        self.btn_new.setIcon(icon("plus", THEMES[self.theme]["onaccent"], 18))
        self.btn_open.setIcon(icon("folder", t["text"], 18))
        self.btn_theme.setIcon(icon("moon" if self.theme == "dark" else "sun", t["muted"], 14))
        self.btn_theme.setText(" Dark" if self.theme == "dark" else " Light")
        self.btn_theme.setToolTip("Switch to light theme" if self.theme == "dark" else "Switch to dark theme")
        self._paint_ready()
        self.update()

    def toggle_theme(self):
        self.set_theme("light" if self.theme == "dark" else "dark")
        self.themeChanged.emit(self.theme)

    def set_recent(self, paths):
        self._rows_data = [describe_project(p) for p in paths]
        self._render_rows()

    def refresh_recent(self):
        paths = []
        for path in _read_paths():
            if os.path.abspath(path) in self._removed_recent:
                continue
            info = describe_project(path)
            if not info.get("exists"):
                continue
            if info.get("is_default") and not info.get("has_content"):
                continue
            paths.append(path)
        self.set_recent(paths)

    def _render_rows(self):
        while self.rows_layout.count():
            item = self.rows_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self.search.setVisible(True)
        q = self.search.text().strip().lower()
        shown = [d for d in self._rows_data
                 if not q or q in " ".join(
                     str(d.get(key) or "")
                     for key in ("name", "type", "path")).lower()]
        if not self._rows_data:
            art = HairlineEmptyState(self.theme)
            self.rows_layout.addWidget(art)
            empty = QLabel("No projects yet.\nChoose a type and click New Project to begin.")
            empty.setObjectName("muted")
            empty.setAlignment(Qt.AlignCenter)
            self.rows_layout.addWidget(empty)
        if getattr(self, "_recent_view", "list") == "grid" and shown:
            for index in range(0, len(shown), 2):
                row_host = QWidget()
                row = QHBoxLayout(row_host)
                row.setContentsMargins(0, 0, 0, 0)
                row.setSpacing(12)
                for d in shown[index:index + 2]:
                    card = ProjectCard(d)
                    card.openRequested.connect(self._open_row)
                    card.removeRequested.connect(self._remove_row)
                    row.addWidget(card, 1)
                if len(shown[index:index + 2]) == 1:
                    row.addStretch(1)
                self.rows_layout.addWidget(row_host)
        else:
            for d in shown:
                r = ProjectRow(d)
                r.openRequested.connect(self._open_row)
                r.removeRequested.connect(self._remove_row)
                r.deleteRequested.connect(self._remove_row)
                self.rows_layout.addWidget(r)
        self.rows_layout.addStretch()
        QTimer.singleShot(
            0, lambda: self.scroll.verticalScrollBar().setValue(0))

    def _browse_media(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Choose media",
            "",
            "Media (*.mp4 *.mov *.mkv *.webm *.avi *.png *.jpg *.jpeg "
            "*.webp *.pdf);;All files (*.*)")
        if files:
            self.filesDropped.emit(files)

    def _open_row(self, path):
        if os.path.isfile(path):
            self.projectSelected.emit(path)

    def _remove_row(self, path):
        absolute = os.path.abspath(path)
        remove_recent(absolute)
        self._removed_recent.add(absolute)
        self.refresh_recent()

    def set_readiness(self, issues):
        """issues: None = unknown (card hidden), [] = all good, ['GPU encoder', ...] = needs attention."""
        self._issues = issues
        self._paint_ready()

    def _paint_ready(self):
        t = THEMES[self.theme]
        if self._issues is None:
            self.ready.setVisible(False)
            return
        self.ready.setVisible(True)
        ok = not self._issues
        self.ready_dot.setStyleSheet("color: %s; background: transparent;" % (t["ok"] if ok else t["warn"]))
        self.ready_text.setText("Ready" if ok else "%d setup item%s %s attention (%s)" % (
            len(self._issues), "" if len(self._issues) == 1 else "s",
            "needs" if len(self._issues) == 1 else "need", ", ".join(self._issues)))
        self.btn_fix.setVisible(not ok)


def apply_titlebar_theme(window, theme):
    """Windows 10/11: make the native title bar follow the theme. No-op elsewhere."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        hwnd = int(window.winId())
        val = ctypes.c_int(1 if theme == "dark" else 0)
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (Win11 / older Win10)
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), 4) == 0:
                break
    except Exception:
        pass


