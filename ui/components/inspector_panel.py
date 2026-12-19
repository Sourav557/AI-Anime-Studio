"""Inspector tabs: Video / Color / Speed / Audio (M2).

Filmora-pattern adoption (section cards with enable toggles,
slider+numeric pairs, keyframe diamonds, presets before manual
sliders) in AI Anime Studio's own tokens and layout. No Filmora
assets, icons or branding.

The widget is dumb about persistence: every edit goes through the
host callback ``on_edit(label, mutator)`` where ``mutator(clip)``
mutates the selected clip; the host wraps it in an undo command and
calls :meth:`InspectorTabs.set_clip` again with fresh state.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy,
    QSlider, QTabWidget,
    QVBoxLayout, QWidget,
)

from core.editor.inspector import (
    ANIMATION_DIRECTIONS, ANIMATION_PRESETS,
    GRADE_PRESETS, SPEED_RAMP_PRESETS, apply_animation, apply_grade,
    apply_speed_preset, apply_uniform_speed, inspector_state,
    keyframe_at, reset_color, segments_valid, toggle_keyframe,
)
from ui.theme.tokens import PAINT

BLEND_MODES = ["normal", "screen", "multiply", "add", "overlay",
               "softlight", "difference", "darken", "lighten"]
FIT_MODES = [("fit", "Fit (bars / blur)"), ("fill", "Fill (crop)"),
             ("stretch", "Stretch")]


def _label(text, width=68):
    label = QLabel(text)
    label.setFixedWidth(width)
    label.setObjectName("fieldLabel11")
    return label


def _hint(text):
    label = QLabel(text)
    label.setWordWrap(True)
    label.setObjectName("hintLabel10")
    return label


class CurveEditorWidget(QWidget):
    """RGB curve point editor (master/R/G/B) for the Color tab.

    Click empty space to add a point, drag to move, right-click a
    point to delete it. Emits curvesChanged(dict) on release; the
    host commits it through the normal undoable on_edit path.
    """

    curvesChanged = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.channel = "master"
        self.curves = {}
        self._drag = None
        self.setMinimumHeight(130)
        self.setAccessibleName("Color curve editor")
        self.setToolTip(
            "Click to add a curve point, drag to move, "
            "right-click to delete")

    def set_curves(self, curves):
        from core.editor.color_curves import normalize_curves
        self.curves = normalize_curves(curves)
        self.update()

    def _points(self):
        return [list(p) for p in self.curves.get(
            self.channel, [[0.0, 0.0], [1.0, 1.0]])]

    def _to_xy(self, point):
        return (8 + point[0] * (self.width() - 16),
                self.height() - 8 - point[1] * (self.height() - 16))

    def _from_xy(self, pos):
        x = (pos.x() - 8) / max(1, self.width() - 16)
        y = 1.0 - (pos.y() - 8) / max(1, self.height() - 16)
        return [max(0.0, min(1.0, x)), max(0.0, min(1.0, y))]

    def paintEvent(self, event):
        from PySide6.QtGui import QColor, QPainter, QPen
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor(PAINT["inset"]))
        painter.setPen(QPen(QColor(PAINT["border"]), 1))
        for frac in (0.25, 0.5, 0.75):
            x = 8 + frac * (self.width() - 16)
            y = 8 + frac * (self.height() - 16)
            painter.drawLine(int(x), 8, int(x), self.height() - 8)
            painter.drawLine(8, int(y), self.width() - 8, int(y))
        colors = {"master": PAINT["text"], "r": PAINT["danger"],
                  "g": PAINT["teal"], "b": PAINT["accent_text"]}
        points = self._points()
        painter.setPen(QPen(QColor(colors[self.channel]), 2))
        for first, second in zip(points, points[1:]):
            x1, y1 = self._to_xy(first)
            x2, y2 = self._to_xy(second)
            painter.drawLine(int(x1), int(y1), int(x2), int(y2))
        painter.setBrush(QColor(colors[self.channel]))
        for point in points:
            x, y = self._to_xy(point)
            painter.drawEllipse(int(x) - 4, int(y) - 4, 8, 8)
        painter.end()

    def _hit(self, pos):
        for index, point in enumerate(self._points()):
            x, y = self._to_xy(point)
            if abs(pos.x() - x) <= 8 and abs(pos.y() - y) <= 8:
                return index
        return None

    def _commit(self, points):
        from core.editor.color_curves import normalize_curves
        curves = dict(self.curves)
        curves[self.channel] = points
        self.curves = normalize_curves(curves)
        self.curvesChanged.emit(dict(self.curves))
        self.update()

    def mousePressEvent(self, event):
        pos = event.position()
        points = self._points()
        hit = self._hit(pos)
        if event.button() == Qt.RightButton:
            if hit is not None and len(points) > 2:
                points.pop(hit)
                self._commit(points)
            return
        if event.button() != Qt.LeftButton:
            return
        if hit is None:
            points.append(self._from_xy(pos))
            points.sort(key=lambda p: p[0])
            hit = points.index(
                min(points, key=lambda p: abs(p[0] - self._from_xy(pos)[0])))
            self.curves = dict(self.curves)
            self.curves[self.channel] = points
        self._drag = hit
        self.update()

    def mouseMoveEvent(self, event):
        if self._drag is None:
            return
        points = self._points()
        if 0 <= self._drag < len(points):
            points[self._drag] = self._from_xy(event.position())
            self.curves = dict(self.curves)
            self.curves[self.channel] = points
            self.update()

    def mouseReleaseEvent(self, event):
        if self._drag is None:
            return
        self._drag = None
        self._commit(self._points())


class _ParamRow(QWidget):
    """Slider + numeric pair with optional keyframe diamond."""

    def __init__(self, panel, spec):
        super().__init__()
        self.panel = panel
        self.spec = spec
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(_label(spec["label"]))
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setMinimumWidth(48)
        self.slider.setAccessibleName(spec["label"])
        scale = spec.get("scale", 100)
        self.slider.setRange(int(spec["min"] * scale),
                             int(spec["max"] * scale))
        self.spin = QDoubleSpinBox()
        self.spin.setRange(spec["min"], spec["max"])
        self.spin.setDecimals(spec.get("decimals", 2))
        self.spin.setSingleStep(spec.get("step", 0.01))
        self.spin.setKeyboardTracking(False)
        self.spin.setButtonSymbols(QDoubleSpinBox.NoButtons)
        self.spin.setFixedWidth(58)
        if spec.get("suffix"):
            self.spin.setSuffix(spec["suffix"])
        self.diamond = None
        if spec.get("keyframe"):
            self.diamond = QPushButton("◇")
            self.diamond.setFixedWidth(22)
            self.diamond.setToolTip(
                f"Toggle {spec['label']} keyframe at playhead")
            self.diamond.setAccessibleName(
                f"{spec['label']} keyframe")
            self.diamond.clicked.connect(self._toggle_keyframe)
        layout.addWidget(self.slider, 1)
        layout.addWidget(self.spin)
        if self.diamond is not None:
            layout.addWidget(self.diamond)
        self._syncing = False
        self.slider.valueChanged.connect(self._slider_changed)
        self.slider.sliderReleased.connect(self._commit_slider)
        self.spin.editingFinished.connect(
            lambda: self._commit(self.spin.value()))

    def _slider_changed(self, raw):
        if self._syncing:
            return
        value = raw / self.spec.get("scale", 100)
        self.spin.blockSignals(True)
        self.spin.setValue(value)
        self.spin.blockSignals(False)
        if not self.slider.isSliderDown():
            self._commit(value)

    def _commit_slider(self):
        self._commit(self.slider.value() / self.spec.get("scale", 100))

    def _commit(self, value):
        clip = self.panel.clip
        if clip is None:
            return
        if abs(self.spec["get"](clip) - value) < 1e-9:
            return
        setter = self.spec["set"]
        self.panel.commit(
            f"Inspector {self.spec['label']}",
            lambda c, s=setter, v=value: s(c, v))

    def _toggle_keyframe(self):
        clip = self.panel.clip
        if clip is None:
            return
        param = self.spec["keyframe"]
        local = self.panel.local_playhead()
        getter = self.spec.get("keyframe_value")
        value = getter(clip) if getter else self.spec["get"](clip)
        self.panel.commit(
            f"Toggle {param} keyframe",
            lambda c, p=param, t=local, v=value:
            toggle_keyframe(c, p, t, v))

    def refresh(self, clip):
        self._syncing = True
        value = self.spec["get"](clip) if clip is not None else \
            self.spec.get("default", self.spec["min"])
        scale = self.spec.get("scale", 100)
        self.slider.blockSignals(True)
        self.spin.blockSignals(True)
        self.slider.setValue(int(round(value * scale)))
        self.spin.setValue(value)
        self.slider.blockSignals(False)
        self.spin.blockSignals(False)
        self._syncing = False
        if self.diamond is not None:
            active = clip is not None and keyframe_at(
                clip, self.spec["keyframe"],
                self.panel.local_playhead()) is not None
            self.diamond.setText("◆" if active else "◇")
            self.diamond.setStyleSheet(
                "color:" + (PAINT["accent_text"] if active
                            else PAINT["muted"])
                + "; font-size:12px; padding:0;")


class _Section(QFrame):
    """Section card: enable toggle + title + reset, then rows."""

    def __init__(self, panel, title, enable_key=None, on_reset=None,
                 enable_get=None, enable_set=None):
        super().__init__()
        self.panel = panel
        self.enable_key = enable_key
        self.enable_get = enable_get
        self.enable_set = enable_set
        self.setObjectName("inspectorSection")
        self.setStyleSheet(
            "QFrame#inspectorSection { background:" + PAINT["card"]
            + "; border:1px solid " + PAINT["border"]
            + "; border-radius:8px; }")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(8, 6, 8, 8)
        self.body.setSpacing(4)
        header = QHBoxLayout()
        header.setSpacing(4)
        self.toggle = None
        if enable_key or enable_get:
            self.toggle = QCheckBox()
            self.toggle.setChecked(True)
            self.toggle.setToolTip(f"Enable {title}")
            self.toggle.setAccessibleName(f"Enable {title}")
            self.toggle.toggled.connect(self._toggled)
            header.addWidget(self.toggle)
        title_label = QLabel(title.upper())
        title_label.setStyleSheet(
            "color:" + PAINT["text"]
            + "; font-size:11px; font-weight:700;")
        header.addWidget(title_label)
        header.addStretch()
        if on_reset is not None:
            reset = QPushButton("Reset")
            reset.setToolTip(f"Reset {title}")
            reset.setStyleSheet(
                "color:" + PAINT["muted"] + "; font-size:10px;"
                " padding:2px 6px;")
            reset.clicked.connect(lambda: panel.commit(
                f"Reset {title}", on_reset))
            header.addWidget(reset)
        self.body.addLayout(header)
        self.content = QWidget()
        self.content_layout = QVBoxLayout(self.content)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setSpacing(4)
        self.body.addWidget(self.content)

    def _toggled(self, checked):
        if self.panel.clip is None or self.panel._refreshing:
            return
        if self.enable_set is not None:
            setter = self.enable_set
            self.panel.commit(
                "Toggle section",
                lambda c, s=setter, v=checked: s(c, v))
        else:
            key = self.enable_key
            self.panel.commit(
                "Toggle section",
                lambda c, k=key, v=checked: c.inspector.__setitem__(k, v))

    def refresh(self, clip):
        if self.toggle is None:
            return
        if clip is None:
            enabled = True
        elif self.enable_get is not None:
            enabled = bool(self.enable_get(clip))
        else:
            enabled = bool(inspector_state(clip)[self.enable_key])
        self.toggle.blockSignals(True)
        self.toggle.setChecked(enabled)
        self.toggle.blockSignals(False)
        self.content.setEnabled(enabled)


class InspectorTabs(QTabWidget):
    """Video / Color / Speed / Audio tabs for the selected clip."""

    compare_changed = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("inspectorTabsM2")
        self.setAccessibleName("Inspector Video Color Speed Audio tabs")
        self.clip = None
        self.playhead = 0.0
        self.on_edit = None  # callable(label, mutator)
        self._refreshing = False
        self._last_role = None
        self.rows = {}
        self.sections = []
        self.preset_buttons = {}
        self._build_video()
        self._build_color()
        self._build_speed()
        self._build_audio()
        self.set_clip(None)

    # -- host wiring ---------------------------------------------------
    def commit(self, label, mutator):
        if self.clip is None or self.on_edit is None:
            return
        self.on_edit(label, mutator)

    def local_playhead(self):
        if self.clip is None:
            return 0.0
        return max(0.0, min(self.playhead - self.clip.start,
                            self.clip.duration))

    def set_playhead(self, seconds):
        self.playhead = float(seconds)
        for row in self.rows.values():
            if row.diamond is not None:
                row.refresh(self.clip)

    def set_clip(self, clip):
        self.clip = clip
        self._refreshing = True
        role = getattr(clip, "role", None)
        is_video = role == "video"
        is_audio = role == "audio"
        is_adjustment = role == "adjustment"
        # Tab availability per clip type; Speed applies to both.
        # Adjustment layers carry only a grade: Color tab only.
        self.setTabEnabled(0, is_video)
        self.setTabEnabled(1, is_video or is_adjustment)
        self.setTabEnabled(2, is_video or is_audio)
        self.setTabEnabled(3, is_audio)
        role_changed = role != self._last_role
        self._last_role = role
        if clip is not None and (role_changed
                                 or not self.isTabEnabled(
                                     self.currentIndex())):
            preferred = 3 if is_audio else (1 if is_adjustment else 0)
            if self.isTabEnabled(preferred):
                self.setCurrentIndex(preferred)
            else:
                for index in range(4):
                    if self.isTabEnabled(index):
                        self.setCurrentIndex(index)
                        break
        for row in self.rows.values():
            row.refresh(clip)
        for section in self.sections:
            section.refresh(clip)
        if hasattr(self, "curve_editor"):
            self.curve_editor.set_curves(
                (clip.effects or {}).get("color_curves")
                if clip is not None else None)
        self._refresh_combos(clip)
        self._refresh_preset_states(clip)
        self._refresh_readouts(clip)
        if clip is None:
            self.setCurrentIndex(0)
        self.empty_label.setVisible(clip is None)
        if clip is not None and role == "adjustment":
            self.empty_label.setText(
                "Adjustment layer: the Color grade applies to "
                "everything below it in this range.")
            self.empty_label.setVisible(True)
        elif clip is not None and role == "caption":
            self.empty_label.setText(
                "Caption clip: edit text and style in the Clip / "
                "Effects tabs.")
            self.empty_label.setVisible(True)
        elif clip is None:
            self.empty_label.setText(
                "Select a clip to edit Video, Color, Speed and Audio.")
        self._refreshing = False

    # -- construction helpers ------------------------------------------
    def _page(self, title):
        scroll = QScrollArea()
        scroll.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 6, 4, 6)
        layout.setSpacing(8)
        scroll.setWidget(page)
        self.addTab(scroll, title)
        return layout

    def _section(self, layout, title, **kwargs):
        section = _Section(self, title, **kwargs)
        layout.addWidget(section)
        self.sections.append(section)
        return section

    def _row(self, section, key, spec):
        row = _ParamRow(self, spec)
        section.content_layout.addWidget(row)
        self.rows[key] = row
        return row

    def _combo_row(self, section, label, combo):
        row = QHBoxLayout()
        row.setSpacing(4)
        row.addWidget(_label(label))
        row.addWidget(combo, 1)
        section.content_layout.addLayout(row)
        return combo

    def _preset_grid(self, section, items, on_click, group):
        grid = QGridLayout()
        grid.setSpacing(4)
        for index, (pid, name) in enumerate(items):
            button = QPushButton(name)
            button.setCheckable(True)
            button.setAccessibleName(f"{group} preset {name}")
            button.setStyleSheet(
                "QPushButton { font-size:11px; padding:5px 4px; }"
                "QPushButton:checked { border:1px solid "
                + PAINT["accent"] + "; color:" + PAINT["accent_text"]
                + "; }")
            button.clicked.connect(
                lambda _checked=False, p=pid: on_click(p))
            grid.addWidget(button, index // 2, index % 2)
            self.preset_buttons[(group, pid)] = button
        section.content_layout.addLayout(grid)

    # -- Video ----------------------------------------------------------
    def _build_video(self):
        layout = self._page("Video")
        self.empty_label = _hint(
            "Select a clip to edit Video, Color, Speed and Audio.")
        layout.addWidget(self.empty_label)

        def reset_transform(clip):
            clip.scale, clip.position_x, clip.position_y = 1.0, 0.0, 0.0
            clip.rotation, clip.opacity = 0.0, 1.0
        transform = self._section(
            layout, "Transform", enable_key="transform_enabled",
            on_reset=reset_transform)
        self._row(transform, "scale", {
            "label": "Scale", "min": 10, "max": 250, "scale": 1,
            "decimals": 0, "step": 1, "suffix": "%", "default": 100,
            "keyframe": "scale",
            "keyframe_value": lambda c: c.scale,
            "get": lambda c: c.scale * 100,
            "set": lambda c, v: setattr(c, "scale", v / 100.0)})
        self._row(transform, "position_x", {
            "label": "Position X", "min": -2000, "max": 2000, "scale": 1,
            "decimals": 0, "step": 5, "suffix": " px", "default": 0,
            "keyframe": "position",
            "get": lambda c: c.position_x,
            "set": lambda c, v: setattr(c, "position_x", v)})
        self._row(transform, "position_y", {
            "label": "Position Y", "min": -2000, "max": 2000, "scale": 1,
            "decimals": 0, "step": 5, "suffix": " px", "default": 0,
            "get": lambda c: c.position_y,
            "set": lambda c, v: setattr(c, "position_y", v)})
        self._row(transform, "rotation", {
            "label": "Rotation", "min": -180, "max": 180, "scale": 1,
            "decimals": 0, "step": 1, "suffix": "°", "default": 0,
            "keyframe": "rotation",
            "get": lambda c: c.rotation,
            "set": lambda c, v: setattr(c, "rotation", v)})
        self._row(transform, "opacity", {
            "label": "Opacity", "min": 0, "max": 100, "scale": 1,
            "decimals": 0, "step": 1, "suffix": "%", "default": 100,
            "keyframe": "opacity",
            "keyframe_value": lambda c: c.opacity,
            "get": lambda c: c.opacity * 100,
            "set": lambda c, v: setattr(c, "opacity", v / 100.0)})

        compositing = self._section(
            layout, "Compositing", enable_key="compositing_enabled",
            on_reset=lambda c: (setattr(c, "blend_mode", "normal"),
                                c.inspector.__setitem__("fit_mode", "fit")))
        self.blend_combo = QComboBox()
        self.blend_combo.addItems(BLEND_MODES)
        self.blend_combo.setAccessibleName("Blend mode")
        self.blend_combo.currentTextChanged.connect(
            lambda mode: self.commit(
                "Blend mode",
                lambda c, m=mode: setattr(c, "blend_mode", m))
            if not self._refreshing and mode else None)
        self._combo_row(compositing, "Blend", self.blend_combo)
        self.fit_combo = QComboBox()
        for value, name in FIT_MODES:
            self.fit_combo.addItem(name, value)
        self.fit_combo.setAccessibleName("Fit mode")
        self.fit_combo.currentIndexChanged.connect(
            lambda _i: self.commit(
                "Fit mode",
                lambda c, v=self.fit_combo.currentData():
                c.inspector.__setitem__("fit_mode", v))
            if not self._refreshing else None)
        self._combo_row(compositing, "Frame", self.fit_combo)
        compositing.content_layout.addWidget(_hint(
            "Blend applies on overlay tracks; base clips composite "
            "normally. Fit keeps bars/blur, Fill crops, Stretch distorts."))

        animation = self._section(
            layout, "Animation", enable_key="animation_enabled",
            on_reset=lambda c: apply_animation(c, "none"))
        self._preset_grid(
            animation, ANIMATION_PRESETS,
            lambda pid: self.commit(
                "Animation preset",
                lambda c, p=pid: apply_animation(
                    c, p,
                    self.direction_combo.currentData(),
                    float(inspector_state(c)["animation_duration"]))),
            "animation")
        self.direction_combo = QComboBox()
        for direction in ANIMATION_DIRECTIONS:
            self.direction_combo.addItem(direction.title(), direction)
        self.direction_combo.setAccessibleName("Animation direction")
        self._combo_row(animation, "Direction", self.direction_combo)
        self._row(animation, "animation_duration", {
            "label": "Ramp", "min": 0.1, "max": 3.0, "scale": 100,
            "decimals": 2, "step": 0.1, "suffix": " s", "default": 0.6,
            "get": lambda c: float(
                inspector_state(c)["animation_duration"]),
            "set": lambda c, v: apply_animation(
                c, str(inspector_state(c)["animation_preset"]),
                str(inspector_state(c)["animation_direction"]), v)
            if inspector_state(c)["animation_preset"] != "none"
            else c.inspector.__setitem__("animation_duration", v)})
        animation.content_layout.addWidget(_hint(
            "Presets bake into opacity/scale/position keyframes "
            "(replacing those lists) and render in export."))
        layout.addStretch()

    # -- Color ----------------------------------------------------------
    def _color_row(self, section, key, label, minimum, maximum,
                   default, scale=100, decimals=2):
        self._row(section, f"color_{key}", {
            "label": label, "min": minimum, "max": maximum,
            "scale": scale, "decimals": decimals,
            "step": 1.0 / scale, "default": default,
            "get": lambda c, k=key, d=default: float(
                c.effects.get(k, d)),
            "set": lambda c, v, k=key: c.effects.__setitem__(k, v)})

    def _build_color(self):
        layout = self._page("Color")
        grades = self._section(
            layout, "Preset Grades", on_reset=reset_color,
            enable_get=lambda c: float(
                c.effects.get("color_enabled", 1.0)) != 0.0,
            enable_set=lambda c, v: c.effects.__setitem__(
                "color_enabled", 1.0 if v else 0.0))
        self._preset_grid(
            grades, [(pid, name) for pid, name, _v in GRADE_PRESETS],
            lambda pid: self.commit(
                "Color grade",
                lambda c, p=pid: apply_grade(c, p)),
            "grade")
        self.compare_button = QPushButton("Before / After: After")
        self.compare_button.setCheckable(True)
        self.compare_button.setAccessibleName("Before after compare")
        self.compare_button.setToolTip(
            "Show the ungraded frame in the program monitor")
        self.compare_button.toggled.connect(self._compare_toggled)
        grades.content_layout.addWidget(self.compare_button)

        white = self._section(layout, "White Balance",
                              on_reset=lambda c: c.effects.update(
                                  {"temperature": 0.0, "tint": 0.0}))
        self._color_row(white, "temperature", "Temperature", -1, 1, 0)
        self._color_row(white, "tint", "Tint", -1, 1, 0)

        light = self._section(layout, "Light",
                              on_reset=lambda c: c.effects.update({
                                  "exposure": 0.0, "brightness": 0.0,
                                  "contrast": 1.0, "highlights": 0.0,
                                  "shadows": 0.0}))
        self._color_row(light, "exposure", "Exposure", -1, 1, 0)
        self._color_row(light, "brightness", "Brightness", -0.5, 0.5, 0)
        self._color_row(light, "contrast", "Contrast", 0, 2, 1)
        self._color_row(light, "highlights", "Highlights", -1, 1, 0)
        self._color_row(light, "shadows", "Shadows", -1, 1, 0)

        color = self._section(layout, "Color / HSL",
                              on_reset=lambda c: c.effects.update({
                                  "saturation": 1.0, "vibrance": 0.0,
                                  "hue": 0.0, "hsl_saturation": 1.0}))
        self._color_row(color, "saturation", "Saturation", 0, 2, 1)
        self._color_row(color, "vibrance", "Vibrance", -1, 1, 0)
        self._color_row(color, "hue", "Hue shift", -180, 180, 0,
                        scale=1, decimals=0)
        self._color_row(color, "hsl_saturation", "HSL saturation",
                        0, 2, 1)

        curves_section = self._section(
            layout, "Curves",
            on_reset=lambda c: c.effects.pop("color_curves", None))
        curve_row = QHBoxLayout()
        self.curve_channel = QComboBox()
        for channel, label in (("master", "Master"), ("r", "Red"),
                               ("g", "Green"), ("b", "Blue")):
            self.curve_channel.addItem(label, channel)
        self.curve_channel.setAccessibleName("Curve channel")
        curve_row.addWidget(self.curve_channel)
        for preset_id, label in (("s_curve", "S-curve"),
                                 ("lifted_blacks", "Lift blacks"),
                                 ("faded", "Faded"),
                                 ("identity", "Reset")):
            button = QPushButton(label)
            button.clicked.connect(
                lambda checked=False, pid=preset_id: self._curve_preset(pid))
            curve_row.addWidget(button)
        curves_section.content_layout.addLayout(curve_row)
        self.curve_editor = CurveEditorWidget()
        self.curve_channel.currentIndexChanged.connect(
            lambda _i: setattr(
                self.curve_editor, "channel",
                self.curve_channel.currentData())
            or self.curve_editor.update())
        self.curve_editor.curvesChanged.connect(self._curves_changed)
        curves_section.content_layout.addWidget(self.curve_editor)

        finish = self._section(layout, "Finish",
                               on_reset=lambda c: c.effects.update(
                                   {"vignette": 0.0, "gamma": 1.0}))
        self._color_row(finish, "vignette", "Vignette", 0, 1, 0)
        self._color_row(finish, "gamma", "Gamma", 0.5, 2, 1)
        layout.addWidget(_hint(
            "All controls render via ffmpeg exposure/eq/colorbalance/"
            "hue/vibrance/curves/vignette. Program-monitor preview "
            "approximates the same grade (LUT files are export-only)."))
        layout.addStretch()

    def _curves_changed(self, curves):
        def mutate(clip, curves=curves):
            if curves:
                clip.effects["color_curves"] = curves
                clip.effects["color_enabled"] = 1.0
            else:
                clip.effects.pop("color_curves", None)
        self.commit("Color curves", mutate)

    def _curve_preset(self, preset_id):
        from core.editor.color_curves import set_curve_preset
        self.commit("Curve preset",
                    lambda c, pid=preset_id: set_curve_preset(c, pid))

    def _compare_toggled(self, checked):
        self.compare_button.setText(
            "Before / After: Before" if checked
            else "Before / After: After")
        self.compare_changed.emit(checked)

    # -- Speed ----------------------------------------------------------
    def _build_speed(self):
        layout = self._page("Speed")
        uniform = self._section(
            layout, "Uniform Speed",
            on_reset=lambda c: apply_uniform_speed(c, 1.0))
        self._row(uniform, "speed", {
            "label": "Speed", "min": 0.1, "max": 4.0, "scale": 100,
            "decimals": 2, "step": 0.05, "suffix": "x", "default": 1.0,
            "get": lambda c: float(c.speed),
            "set": lambda c, v: apply_uniform_speed(c, v)})
        self.speed_readout = _hint("")
        uniform.content_layout.addWidget(self.speed_readout)
        uniform.content_layout.addWidget(_hint(
            "Duration updates to keep the same source span. Linked "
            "narration and caption clips are not retimed — trim or "
            "ripple them separately."))

        ramping = self._section(
            layout, "Speed Ramping",
            on_reset=lambda c: apply_uniform_speed(c, 1.0))
        self._preset_grid(
            ramping, [(pid, name) for pid, name, _s in SPEED_RAMP_PRESETS],
            lambda pid: self.commit(
                "Speed ramp preset",
                lambda c, p=pid: apply_speed_preset(c, p)),
            "speed")
        self.segments_readout = _hint("")
        ramping.content_layout.addWidget(self.segments_readout)
        ramping.content_layout.addWidget(_hint(
            "Presets store speed segments over the clip and render "
            "segment-by-segment (setpts / atempo) in export."))
        layout.addStretch()

    # -- Audio ----------------------------------------------------------
    def _build_audio(self):
        layout = self._page("Audio")

        def reset_audio(clip):
            clip.volume = 1.0
            clip.audio_fade_in = clip.audio_fade_out = 0.0
            clip.pan = 0.0
            clip.denoise = clip.normalize_audio = False
            clip.duck = False
            clip.duck_level = 0.35
        section = self._section(layout, "Clip Audio",
                                on_reset=reset_audio)
        self._row(section, "volume", {
            "label": "Volume", "min": 0, "max": 200, "scale": 1,
            "decimals": 0, "step": 1, "suffix": "%", "default": 100,
            "keyframe": "volume",
            "keyframe_value": lambda c: c.volume,
            "get": lambda c: c.volume * 100,
            "set": lambda c, v: setattr(c, "volume", v / 100.0)})
        self.volume_db = _hint("")
        section.content_layout.addWidget(self.volume_db)
        self._row(section, "audio_fade_in", {
            "label": "Fade in", "min": 0, "max": 5, "scale": 100,
            "decimals": 2, "step": 0.1, "suffix": " s", "default": 0,
            "get": lambda c: float(c.audio_fade_in),
            "set": lambda c, v: setattr(c, "audio_fade_in", v)})
        self._row(section, "audio_fade_out", {
            "label": "Fade out", "min": 0, "max": 5, "scale": 100,
            "decimals": 2, "step": 0.1, "suffix": " s", "default": 0,
            "get": lambda c: float(c.audio_fade_out),
            "set": lambda c, v: setattr(c, "audio_fade_out", v)})
        self._row(section, "pan", {
            "label": "Pan", "min": -100, "max": 100, "scale": 1,
            "decimals": 0, "step": 1, "default": 0,
            "get": lambda c: c.pan * 100,
            "set": lambda c, v: setattr(c, "pan", v / 100.0)})

        cleanup = self._section(layout, "Cleanup / Mix")
        self.denoise_check = QCheckBox("Denoise (afftdn)")
        self.denoise_check.toggled.connect(
            lambda v: self.commit(
                "Denoise",
                lambda c, value=v: setattr(c, "denoise", value))
            if not self._refreshing else None)
        cleanup.content_layout.addWidget(self.denoise_check)
        self.normalize_check = QCheckBox("Normalize (dynaudnorm)")
        self.normalize_check.toggled.connect(
            lambda v: self.commit(
                "Normalize audio",
                lambda c, value=v: setattr(c, "normalize_audio", value))
            if not self._refreshing else None)
        cleanup.content_layout.addWidget(self.normalize_check)
        self.duck_check = QCheckBox("Duck under other audio (music)")
        self.duck_check.toggled.connect(
            lambda v: self.commit(
                "Audio ducking",
                lambda c, value=v: setattr(c, "duck", value))
            if not self._refreshing else None)
        cleanup.content_layout.addWidget(self.duck_check)
        self._row(cleanup, "duck_level", {
            "label": "Duck to", "min": 0, "max": 100, "scale": 1,
            "decimals": 0, "step": 1, "suffix": "%", "default": 35,
            "get": lambda c: c.duck_level * 100,
            "set": lambda c, v: setattr(c, "duck_level", v / 100.0)})
        self.bus_combo = QComboBox()
        for value, name in (("dialogue", "Dialogue"),
                            ("music", "Music"),
                            ("effects", "Effects")):
            self.bus_combo.addItem(name, value)
        self.bus_combo.setAccessibleName("Audio bus")
        self.bus_combo.currentIndexChanged.connect(
            lambda _i: self.commit(
                "Audio bus",
                lambda c, v=self.bus_combo.currentData():
                setattr(c, "audio_bus", v))
            if not self._refreshing else None)
        self._combo_row(cleanup, "Bus", self.bus_combo)
        layout.addWidget(_hint(
            "Fades, pan, denoise and normalize render in export "
            "(afade / pan / afftdn / dynaudnorm)."))
        layout.addStretch()

    # -- refresh helpers -------------------------------------------------
    def _refresh_combos(self, clip):
        state = inspector_state(clip) if clip is not None else {}
        for combo, value in (
                (self.blend_combo,
                 getattr(clip, "blend_mode", "normal")),
                (self.direction_combo,
                 state.get("animation_direction", "left"))):
            combo.blockSignals(True)
            if combo is self.blend_combo:
                combo.setCurrentText(str(value))
            else:
                combo.setCurrentIndex(
                    max(0, combo.findData(value)))
            combo.blockSignals(False)
        for combo, value in (
                (self.fit_combo, state.get("fit_mode", "fit")),
                (self.bus_combo,
                 getattr(clip, "audio_bus", "dialogue"))):
            combo.blockSignals(True)
            combo.setCurrentIndex(max(0, combo.findData(value)))
            combo.blockSignals(False)
        for check, value in (
                (self.denoise_check, getattr(clip, "denoise", False)),
                (self.normalize_check,
                 getattr(clip, "normalize_audio", False)),
                (self.duck_check, getattr(clip, "duck", False))):
            check.blockSignals(True)
            check.setChecked(bool(value))
            check.blockSignals(False)

    def _refresh_preset_states(self, clip):
        state = inspector_state(clip) if clip is not None else {}
        active = {
            "grade": state.get("color_preset", "none"),
            "animation": state.get("animation_preset", "none"),
            "speed": state.get("speed_preset", "uniform"),
        }
        for (group, pid), button in self.preset_buttons.items():
            button.blockSignals(True)
            button.setChecked(active.get(group) == pid)
            button.blockSignals(False)

    def _refresh_readouts(self, clip):
        if clip is None:
            self.speed_readout.setText("")
            self.segments_readout.setText("")
            self.volume_db.setText("")
            return
        self.speed_readout.setText(
            f"Duration {clip.duration:.2f}s at {clip.speed:.2f}x")
        segments = getattr(clip, "speed_segments", []) or []
        if segments_valid(segments):
            self.segments_readout.setText("Segments: " + "  ".join(
                f"{int(s['start'] * 100)}-{int(s['end'] * 100)}% "
                f"@{s['speed']:.2f}x" for s in segments))
        else:
            self.segments_readout.setText(
                "No ramp segments (uniform speed).")
        import math
        volume = max(0.0, float(clip.volume))
        db = (f"{20 * math.log10(volume):+.1f} dB"
              if volume > 0 else "-inf dB")
        self.volume_db.setText(f"Volume {volume * 100:.0f}% ({db})")
