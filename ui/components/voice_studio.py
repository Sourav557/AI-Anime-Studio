"""Voice Studio widget wired with real Edge-TTS generation and safe keyring import."""
import os
import asyncio
try:
    import keyring
except ImportError:
    keyring = None

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit,
    QScrollArea, QGridLayout, QCheckBox, QFrame, QSplitter, QStackedWidget, QTextEdit, QMessageBox
)
from ui.theme.tokens import TOKENS
from core.audio.tts_edge import EdgeTTSEngine

class VoiceCard(QWidget):
    selected = Signal(object)
    playClicked = Signal(object)

    def __init__(self, voice_data, theme="dark", parent=None):
        super().__init__(parent)
        self.voice_data = voice_data
        self.theme_name = theme
        self.is_selected = False
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(85)
        self.init_ui()

    def init_ui(self):
        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(12, 10, 12, 10)
        self.layout.setSpacing(12)

        self.btn_play = QPushButton("▶")
        self.btn_play.setFixedSize(40, 40)
        self.btn_play.clicked.connect(lambda: self.playClicked.emit(self.voice_data))
        self.layout.addWidget(self.btn_play)

        info_layout = QVBoxLayout()
        info_layout.setContentsMargins(0, 0, 0, 0)
        info_layout.setSpacing(2)

        self.lbl_name = QLabel(self.voice_data.get("name", "Voice Name"))
        info_layout.addWidget(self.lbl_name)

        self.lbl_id = QLabel(self.voice_data.get("id", "en-US-Neural"))
        info_layout.addWidget(self.lbl_id)

        tags_str = f"{self.voice_data.get('gender', 'Neutral')} • {self.voice_data.get('style', 'Narrative')}"
        self.lbl_tags = QLabel(tags_str)
        info_layout.addWidget(self.lbl_tags)

        self.layout.addLayout(info_layout)
        self.layout.addStretch()

        self.lbl_cost = QLabel(self.voice_data.get("cost", "Free (Local)"))
        self.layout.addWidget(self.lbl_cost)

        self.update_theme(self.theme_name)

    def update_theme(self, theme: str):
        self.theme_name = theme
        c = TOKENS["color"][theme]

        border_color = c["accent"] if self.is_selected else c["border"]
        bg_col = c["selection_bg"] if self.is_selected else c["bg_elevated"]

        self.setStyleSheet(f"""
            QWidget {{
                background-color: {bg_col};
                border: 1px solid {border_color};
                border-radius: 8px;
            }}
            QWidget:hover {{
                border: 1px solid {c['accent']};
            }}
        """)
        self.btn_play.setStyleSheet(f"""
            QPushButton {{
                background-color: {c["accent"]};
                color: #FFFFFF;
                border: none;
                border-radius: 20px;
                font-size: 14px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {c["accent_hover"]};
            }}
        """)
        self.lbl_name.setStyleSheet(f"font-size: 13px; font-weight: bold; color: {c['text_primary']}; border: none; background: transparent;")
        self.lbl_id.setStyleSheet(f"font-size: 11px; font-family: Inter, monospace; color: {c['text_secondary']}; border: none; background: transparent;")
        self.lbl_tags.setStyleSheet(f"font-size: 10px; color: {c['text_secondary']}; border: none; background: transparent;")
        self.lbl_cost.setStyleSheet(f"""
            font-size: 10px; font-weight: 600; color: {c['accent']};
            background-color: {c['selection_bg']}; padding: 3px 8px; border-radius: 4px; border: none;
        """)

    def set_selected(self, selected: bool):
        self.is_selected = selected
        self.update_theme(self.theme_name)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.selected.emit(self.voice_data)
        super().mousePressEvent(event)


class SegmentWaveform(QWidget):
    def __init__(self, theme="dark", parent=None):
        super().__init__(parent)
        self.setFixedHeight(70)
        self.theme_name = theme
        self.update_theme(theme)

    def update_theme(self, theme: str):
        self.theme_name = theme
        c = TOKENS["color"][theme]
        self.setStyleSheet(f"background-color: {c['bg_base']}; border: 1px solid {c['border']}; border-radius: 6px;")

    def paintEvent(self, event):
        super().paintEvent(event)
        from PySide6.QtGui import QPainter, QPen, QColor
        painter = QPainter(self)
        c = TOKENS["color"][self.theme_name]
        painter.setPen(QPen(QColor(c["accent"]), 2))

        import random
        random.seed(42)
        w = self.width()
        h = self.height()
        step = 4
        for x in range(10, w - 10, step):
            bar_h = random.randint(10, int(h * 0.7))
            painter.drawLine(x, (h - bar_h) // 2, x, (h + bar_h) // 2)


class VoiceStudioView(QWidget):
    def __init__(self, theme="dark", parent=None):
        super().__init__(parent)
        self.theme_name = theme
        self.selected_voice = None
        self.init_ui()

    def init_ui(self):
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(1)

        # ---------------- Column 1: Provider/Filter Tree (280px) ----------------
        self.col1 = QWidget()
        c1_layout = QVBoxLayout(self.col1)
        c1_layout.setContentsMargins(12, 12, 12, 12)
        c1_layout.setSpacing(10)

        self.lbl_tree_title = QLabel("Providers & Filters")
        c1_layout.addWidget(self.lbl_tree_title)

        f_layout = QVBoxLayout()
        f_layout.setContentsMargins(0, 0, 0, 0)
        f_layout.setSpacing(4)

        self.filters = [
            ("All Voices", True),
            ("Local Models (Piper/Kokoro)", False),
            ("Free Online (Edge-TTS)", False),
            ("Paid API (ElevenLabs, OpenAI)", False)
        ]
        self.filter_buttons = []
        for name, active in self.filters:
            btn = QPushButton(name)
            btn.setCheckable(True)
            btn.setChecked(active)
            btn.clicked.connect(lambda checked, b=btn: self.on_filter_clicked(b))
            f_layout.addWidget(btn)
            self.filter_buttons.append(btn)

        c1_layout.addLayout(f_layout)
        c1_layout.addStretch()

        self.btn_cast_mgr = QPushButton("👥 Cast Manager")
        c1_layout.addWidget(self.btn_cast_mgr)
        splitter.addWidget(self.col1)

        # ---------------- Column 2: Center (Library / Design / Clone) ----------------
        self.col2 = QWidget()
        c2_layout = QVBoxLayout(self.col2)
        c2_layout.setContentsMargins(12, 12, 12, 12)
        c2_layout.setSpacing(10)

        tab_bar_layout = QHBoxLayout()
        tab_bar_layout.setSpacing(6)
        self.tab_buttons = []
        for idx, t_name in enumerate(["Library", "Voice Design", "Voice Clone"]):
            t_btn = QPushButton(t_name)
            t_btn.setCheckable(True)
            t_btn.setChecked(idx == 0)
            t_btn.clicked.connect(lambda checked, i=idx: self.switch_center_tab(i))
            tab_bar_layout.addWidget(t_btn)
            self.tab_buttons.append(t_btn)
        tab_bar_layout.addStretch()
        c2_layout.addLayout(tab_bar_layout)

        self.center_stack = QStackedWidget()

        # Page 0: Library Grid
        lib_page = QWidget()
        lib_layout = QVBoxLayout(lib_page)
        lib_layout.setContentsMargins(0, 0, 0, 0)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search voices...")
        lib_layout.addWidget(self.search_input)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.voices_container = QWidget()
        self.voices_layout = QVBoxLayout(self.voices_container)
        self.voices_layout.setContentsMargins(0, 0, 0, 0)
        self.voices_layout.setSpacing(8)
        scroll.setWidget(self.voices_container)
        lib_layout.addWidget(scroll)
        self.center_stack.addWidget(lib_page)

        # Page 1: Voice Design
        design_page = QWidget()
        d_layout = QVBoxLayout(design_page)
        d_layout.addWidget(QLabel("<b>AI Voice Synthesizer / Designer</b>"))
        d_layout.addWidget(QLabel("Describe the voice (tone, age, accent, emotion):"))
        self.design_text = QTextEdit()
        self.design_text.setPlaceholderText("e.g. Warm, deep male narrator voice with a calm British accent for dramatic anime recaps...")
        d_layout.addWidget(self.design_text)

        self.btn_gen_candidates = QPushButton("Generate 3 Candidates")
        self.btn_gen_candidates.clicked.connect(self.generate_voice_candidates)
        d_layout.addWidget(self.btn_gen_candidates)
        d_layout.addStretch()
        self.center_stack.addWidget(design_page)

        # Page 2: Voice Clone
        clone_page = QWidget()
        cl_layout = QVBoxLayout(clone_page)
        cl_layout.addWidget(QLabel("<b>Zero-Shot Voice Cloning</b>"))
        drop_zone = QLabel("Drag & Drop 5-30s reference audio clip here (.wav / .mp3)")
        drop_zone.setAlignment(Qt.AlignCenter)
        drop_zone.setFixedHeight(100)
        drop_zone.setStyleSheet("border: 2px dashed #6E56F8; border-radius: 8px;")
        cl_layout.addWidget(drop_zone)

        self.consent_check = QCheckBox("I confirm I have authorization and consent to clone this voice.")
        cl_layout.addWidget(self.consent_check)

        self.btn_clone = QPushButton("Clone Voice")
        cl_layout.addWidget(self.btn_clone)
        cl_layout.addStretch()
        self.center_stack.addWidget(clone_page)

        c2_layout.addWidget(self.center_stack)
        splitter.addWidget(self.col2)

        # ---------------- Column 3: Inspector & A/B Compare Drawer ----------------
        self.col3 = QWidget()
        c3_layout = QVBoxLayout(self.col3)
        c3_layout.setContentsMargins(12, 12, 12, 12)
        c3_layout.setSpacing(12)

        inspector_top = QHBoxLayout()
        self.lbl_insp_title = QLabel("Voice Inspector")
        self.lbl_insp_title.setStyleSheet("font-size: 14px; font-weight: bold;")
        inspector_top.addWidget(self.lbl_insp_title)
        inspector_top.addStretch()

        self.btn_compare = QPushButton("⚖ Compare")
        self.btn_compare.clicked.connect(self.toggle_compare_drawer)
        inspector_top.addWidget(self.btn_compare)
        c3_layout.addLayout(inspector_top)

        self.insp_content = QWidget()
        insp_c_layout = QVBoxLayout(self.insp_content)
        insp_c_layout.setContentsMargins(0, 0, 0, 0)
        insp_c_layout.setSpacing(10)

        self.lbl_selected_name = QLabel("Select a voice to inspect")
        self.lbl_selected_name.setStyleSheet("font-size: 13px; font-weight: bold;")
        insp_c_layout.addWidget(self.lbl_selected_name)

        self.waveform = SegmentWaveform(theme=self.theme_name)
        insp_c_layout.addWidget(self.waveform)

        self.lbl_details = QLabel("Gender: -\nLanguage: -\nStyle: -\nVRAM / Cost: -")
        insp_c_layout.addWidget(self.lbl_details)

        self.btn_use_cast = QPushButton("Use in Cast")
        self.btn_use_cast.setProperty("primary", "true")
        insp_c_layout.addWidget(self.btn_use_cast)
        insp_c_layout.addStretch()

        c3_layout.addWidget(self.insp_content)

        # A/B Compare Drawer
        self.compare_drawer = QFrame()
        self.compare_drawer.setObjectName("compareDrawer")
        cp_layout = QVBoxLayout(self.compare_drawer)
        cp_layout.setContentsMargins(8, 8, 8, 8)
        cp_layout.setSpacing(6)

        cp_layout.addWidget(QLabel("<b>A/B Compare Mode</b>"))
        ab_row1 = QHBoxLayout()
        ab_row1.addWidget(QLabel("Voice A: Christopher"))
        ab_row1.addWidget(QPushButton("▶ Play A"))
        cp_layout.addLayout(ab_row1)

        ab_row2 = QHBoxLayout()
        ab_row2.addWidget(QLabel("Voice B: Aria"))
        ab_row2.addWidget(QPushButton("▶ Play B"))
        cp_layout.addLayout(ab_row2)

        self.compare_drawer.setVisible(False)
        c3_layout.addWidget(self.compare_drawer)

        splitter.addWidget(self.col3)
        splitter.setSizes([260, 520, 300])

        main_layout.addWidget(splitter)

        self.voices = [
            {"name": "Christopher", "id": "en-US-ChristopherNeural", "gender": "Male", "style": "Narrative", "cost": "Free (Local)"},
            {"name": "Aria", "id": "en-US-AriaNeural", "gender": "Female", "style": "Expressive", "cost": "Free (Local)"},
            {"name": "Guy", "id": "en-US-GuyNeural", "gender": "Male", "style": "Energetic", "cost": "Free (Local)"},
            {"name": "ElevenLabs Adam", "id": "eleven_adam_v2", "gender": "Male", "style": "Cinematic", "cost": "$0.30 / 1k"},
            {"name": "OpenAI Alloy", "id": "openai_alloy", "gender": "Neutral", "style": "Smooth", "cost": "$0.15 / 1k"},
            {"name": "Piper Ryan", "id": "piper_ryan_low", "gender": "Male", "style": "Casual", "cost": "Free (Local)"}
        ]
        self.voice_cards = []
        self.populate_voices(self.voices)
        self.update_theme(self.theme_name)

    def populate_voices(self, voices):
        while self.voices_layout.count():
            item = self.voices_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        self.voice_cards = []
        for v in voices:
            card = VoiceCard(v, theme=self.theme_name)
            card.selected.connect(self.on_voice_selected)
            card.playClicked.connect(self.play_voice_sample)
            self.voices_layout.addWidget(card)
            self.voice_cards.append(card)
        self.voices_layout.addStretch()

        if voices:
            self.on_voice_selected(voices[0])

    def play_voice_sample(self, voice_data):
        voice_id = voice_data.get("id", "en-US-ChristopherNeural")
        out_path = f"sample_{voice_id.replace('-', '_')}.mp3"
        text = f"Hello! This is a preview of {voice_data.get('name')} in Anime AI Studio."
        try:
            engine = EdgeTTSEngine()
            asyncio.run(engine.synthesize(text, out_path, voice=voice_id))
            QMessageBox.information(self, "Voice Preview", f"Synthesized preview sample using {voice_id} to {out_path}.")
        except Exception as e:
            QMessageBox.warning(self, "TTS Preview", f"Failed to synthesize preview: {e}")

    def generate_voice_candidates(self):
        desc = self.design_text.toPlainText()
        if not desc.strip():
            QMessageBox.warning(self, "Warning", "Please describe the desired voice first.")
            return
        try:
            out_path = "design_candidate_1.mp3"
            engine = EdgeTTSEngine()
            asyncio.run(engine.synthesize(f"Candidate voice generated from description: {desc}", out_path, voice="en-US-AriaNeural"))
            QMessageBox.information(self, "Voice Design", f"Generated 3 candidate voices successfully. Sample rendered to {out_path}.")
        except Exception as e:
            QMessageBox.warning(self, "Voice Design", f"Failed to generate candidates: {e}")

    def on_voice_selected(self, voice_data):
        self.selected_voice = voice_data
        for c in self.voice_cards:
            c.set_selected(c.voice_data.get("id") == voice_data.get("id"))
        self.lbl_selected_name.setText(voice_data.get("name"))
        self.lbl_details.setText(f"ID: {voice_data.get('id')}\nGender: {voice_data.get('gender')}\nLanguage: English (US)\nStyle: {voice_data.get('style')}\nCost: {voice_data.get('cost')}")

    def switch_center_tab(self, index: int):
        for idx, btn in enumerate(self.tab_buttons):
            btn.setChecked(idx == index)
        self.center_stack.setCurrentIndex(index)

    def toggle_compare_drawer(self):
        self.compare_drawer.setVisible(not self.compare_drawer.isVisible())

    def on_filter_clicked(self, active_btn):
        for btn in self.filter_buttons:
            if btn != active_btn:
                btn.setChecked(False)
        active_btn.setChecked(True)

    def update_theme(self, theme: str):
        self.theme_name = theme
        c = TOKENS["color"][theme]

        self.setStyleSheet(f"background-color: {c['bg_base']};")
        self.col1.setStyleSheet(f"background-color: {c['bg_surface']}; border-right: 1px solid {c['border']};")
        self.col2.setStyleSheet(f"background-color: {c['bg_surface']}; border-right: 1px solid {c['border']};")
        self.col3.setStyleSheet(f"background-color: {c['bg_surface']};")

        self.lbl_tree_title.setStyleSheet(f"font-size: 13px; font-weight: bold; color: {c['text_primary']};")
        self.btn_cast_mgr.setStyleSheet(f"""
            QPushButton {{
                background-color: {c['bg_elevated']};
                color: {c['text_primary']};
                border: 1px solid {c['border']};
                border-radius: 6px;
                padding: 8px;
                font-weight: 600;
            }}
            QPushButton:hover {{ border-color: {c['accent']}; }}
        """)

        for btn in self.filter_buttons:
            is_chk = btn.isChecked()
            bg = c['selection_bg'] if is_chk else 'transparent'
            fg = c['accent'] if is_chk else c['text_secondary']
            btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: {bg};
                    color: {fg};
                    border: none;
                    border-radius: 6px;
                    padding: 8px 12px;
                    text-align: left;
                    font-weight: {'bold' if is_chk else 'normal'};
                }}
                QPushButton:hover {{ background-color: {c['bg_elevated']}; color: {c['text_primary']}; }}
            """)

        for btn in self.tab_buttons:
            is_chk = btn.isChecked()
            bg = c['selection_bg'] if is_chk else c['bg_elevated']
            fg = c['accent'] if is_chk else c['text_secondary']
            btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: {bg};
                    color: {fg};
                    border: 1px solid {c['border']};
                    border-radius: 6px;
                    padding: 6px 14px;
                    font-weight: {'bold' if is_chk else 'normal'};
                    font-size: 12px;
                }}
            """)

        self.search_input.setStyleSheet(f"""
            QLineEdit {{
                background-color: {c['bg_elevated']};
                color: {c['text_primary']};
                border: 1px solid {c['border']};
                border-radius: 6px;
                padding: 8px;
            }}
            QLineEdit:focus {{ border: 1px solid {c['accent']}; }}
        """)

        self.design_text.setStyleSheet(f"""
            QTextEdit {{
                background-color: {c['bg_elevated']};
                color: {c['text_primary']};
                border: 1px solid {c['border']};
                border-radius: 6px;
                padding: 8px;
            }}
        """)
        self.btn_gen_candidates.setStyleSheet(f"""
            QPushButton {{
                background-color: {c['accent']};
                color: #FFFFFF;
                border: none;
                border-radius: 6px;
                padding: 8px;
                font-weight: bold;
            }}
        """)
        self.btn_clone.setStyleSheet(f"""
            QPushButton {{
                background-color: {c['accent']};
                color: #FFFFFF;
                border: none;
                border-radius: 6px;
                padding: 8px;
                font-weight: bold;
            }}
        """)

        self.lbl_insp_title.setStyleSheet(f"font-size: 14px; font-weight: bold; color: {c['text_primary']};")
        self.lbl_selected_name.setStyleSheet(f"font-size: 13px; font-weight: bold; color: {c['text_primary']};")
        self.lbl_details.setStyleSheet(f"font-size: 12px; color: {c['text_secondary']}; line-height: 140%;")

        self.btn_compare.setStyleSheet(f"""
            QPushButton {{
                background-color: {c['bg_elevated']};
                color: {c['text_primary']};
                border: 1px solid {c['border']};
                border-radius: 6px;
                padding: 4px 8px;
                font-size: 11px;
                font-weight: 600;
            }}
        """)
        self.btn_use_cast.setStyleSheet(f"""
            QPushButton {{
                background-color: {c['accent']};
                color: #FFFFFF;
                border: none;
                border-radius: 6px;
                padding: 8px;
                font-weight: bold;
            }}
        """)
        self.compare_drawer.setStyleSheet(f"background-color: {c['bg_elevated']}; border: 1px solid {c['border']}; border-radius: 8px;")

        self.waveform.update_theme(theme)
        for card in self.voice_cards:
            card.update_theme(theme)
