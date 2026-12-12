import os
import sys
import json
import math
import time
import signal
import asyncio
import threading
import websockets
from PySide6.QtCore import Qt, QThread, Signal, QTimer, QPoint, QRectF
from PySide6.QtGui import (
    QPainter, QColor, QBrush, QPen, QFont, QCursor, QPainterPath, QRadialGradient
)
from PySide6.QtWidgets import (
    QApplication, QWidget, QLabel, QVBoxLayout, QMenu, QLineEdit,
    QDialog, QFormLayout, QDoubleSpinBox, QSpinBox, QDialogButtonBox,
    QComboBox
)

os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")

try:
    import winsound
except ImportError:
    winsound = None

EMOTION_COLORS = {
    "idle": QColor("#00E5FF"),
    "happy": QColor("#00E676"),
    "curious": QColor("#FFD54F"),
    "alert": QColor("#FF5252"),
    "tired": QColor("#90A4AE"),
    "focused": QColor("#7C4DFF"),
    "grumpy": QColor("#FF6E40"),
    "sleeping": QColor("#546E7A"),
}

CONTEXT_BADGES = {
    "programando": "DEV",
    "navegando_ou_pesquisando": "WEB",
    "comunicacao_ou_reuniao": "CHAT",
    "ausente_ou_pausa": "AFK",
    "uso_geral": "SYS",
}

DEFAULT_MODELS_BY_PROVIDER = {
    "ollama": "llama3:latest",
    "openai": "gpt-4o-mini",
    "groq": "llama-3.3-70b-versatile",
    "deepseek": "deepseek-chat",
    "gemini": "gemini-2.5-flash",
    "openrouter": "anthropic/claude-3.7-sonnet",
}


def format_tokens(count: int) -> str:
    if count >= 1_000_000:
        return f"{count / 1_000_000:.1f}M"
    if count >= 1_000:
        return f"{count // 1_000}k"
    return str(count)


def play_sound_cue(cue: str | None, enabled: bool = True):
    if not enabled or not cue or cue == "none" or not winsound:
        return

    def _beep_worker():
        try:
            if cue == "chirp":
                winsound.Beep(880, 70)
                winsound.Beep(1175, 90)
            elif cue == "alert_soft":
                winsound.Beep(520, 120)
                winsound.Beep(440, 150)
            elif cue == "alert_urgent":
                for _ in range(3):
                    winsound.Beep(980, 100)
        except Exception:
            pass

    threading.Thread(target=_beep_worker, daemon=True).start()


DIALOG_STYLE = """
    QDialog { background-color: #161922; color: #F5F7FA; font-family: 'Segoe UI'; }
    QLabel { color: #CBD2D9; font-size: 12px; }
    QDoubleSpinBox, QSpinBox, QLineEdit, QComboBox {
        background-color: #222733; color: #00E5FF;
        border: 1px solid #3E4C59; border-radius: 6px; padding: 4px 8px;
        min-width: 190px;
    }
    QComboBox QAbstractItemView {
        background-color: #222733; color: #F5F7FA; selection-background-color: #3E4C59;
    }
    QPushButton {
        background-color: #2B3242; color: #F5F7FA;
        border: 1px solid #3E4C59; border-radius: 6px; padding: 5px 14px;
    }
    QPushButton:hover { border-color: #00E5FF; }
"""


class FinOpsConfigDialog(QDialog):
    def __init__(self, current_stats: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Byte • Configurações FinOps")
        self.setWindowFlags(self.windowFlags() | Qt.WindowStaysOnTopHint)
        self.setStyleSheet(DIALOG_STYLE)

        layout = QFormLayout(self)

        self.budget_spin = QDoubleSpinBox()
        self.budget_spin.setRange(0.10, 10000.00)
        self.budget_spin.setDecimals(2)
        self.budget_spin.setSingleStep(1.00)
        self.budget_spin.setPrefix("$ ")
        self.budget_spin.setValue(float(current_stats.get("daily_budget_usd", 5.0)))

        self.spike_spin = QDoubleSpinBox()
        self.spike_spin.setRange(0.01, 500.00)
        self.spike_spin.setDecimals(2)
        self.spike_spin.setSingleStep(0.05)
        self.spike_spin.setPrefix("$ ")
        self.spike_spin.setValue(float(current_stats.get("spike_threshold_usd", 0.25)))

        self.warn_spin = QSpinBox()
        self.warn_spin.setRange(10, 99)
        self.warn_spin.setSuffix(" %")
        self.warn_spin.setValue(int(current_stats.get("warning_percent", 80)))

        layout.addRow("Orçamento diário:", self.budget_spin)
        layout.addRow("Alerta de pico (1 chamada):", self.spike_spin)
        layout.addRow("Aviso preventivo do teto:", self.warn_spin)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)


class LLMConfigDialog(QDialog):
    def __init__(self, current_stats: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Byte • Cérebro IA (Agnóstico)")
        self.setWindowFlags(self.windowFlags() | Qt.WindowStaysOnTopHint)
        self.setStyleSheet(DIALOG_STYLE)

        layout = QFormLayout(self)

        self.provider_combo = QComboBox()
        self.provider_combo.addItems(["ollama", "openai", "groq", "deepseek", "gemini", "openrouter"])
        current_prov = str(current_stats.get("llm_provider", "ollama")).lower()
        idx = self.provider_combo.findText(current_prov)
        if idx >= 0:
            self.provider_combo.setCurrentIndex(idx)

        self.model_edit = QLineEdit(str(current_stats.get("llm_model", "llama3:latest")))
        self.base_url_edit = QLineEdit()
        self.base_url_edit.setPlaceholderText("Opcional (usa URL padrão do provedor)")

        self.api_key_edit = QLineEdit()
        self.api_key_edit.setEchoMode(QLineEdit.Password)
        self.api_key_edit.setPlaceholderText("Opcional para Ollama local")

        self.provider_combo.currentTextChanged.connect(self._on_provider_changed)

        layout.addRow("Provedor:", self.provider_combo)
        layout.addRow("Modelo:", self.model_edit)
        layout.addRow("Base URL:", self.base_url_edit)
        layout.addRow("API Key:", self.api_key_edit)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def _on_provider_changed(self, provider: str):
        suggested = DEFAULT_MODELS_BY_PROVIDER.get(provider)
        if suggested:
            self.model_edit.setText(suggested)


class WSWorker(QThread):
    payload_received = Signal(dict)

    def __init__(self, uri="ws://127.0.0.1:8000/ws/pet"):
        super().__init__()
        self.uri = uri
        self.ws = None
        self.loop = None

    def run(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.loop.run_until_complete(self.listen())

    async def listen(self):
        while True:
            try:
                async with websockets.connect(self.uri) as websocket:
                    self.ws = websocket
                    async for message in websocket:
                        data = json.loads(message)
                        self.payload_received.emit(data)
            except Exception:
                await asyncio.sleep(3)

    def send_event(self, payload: dict):
        if self.ws and self.loop:
            asyncio.run_coroutine_threadsafe(
                self.ws.send(json.dumps(payload)),
                self.loop
            )


class DesktopPetWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.emotion = "idle"
        self.stats = {
            "cpu": 0,
            "ram": 0,
            "affinity": 50,
            "energy": 90,
            "work_mins": 0,
            "context": "uso_geral",
            "daily_cost_usd": 0.0,
            "language": "pt",
            "daily_budget_usd": 5.0,
            "spike_threshold_usd": 0.25,
            "warning_percent": 80,
            "tokens_today": 0,
            "llm_provider": "ollama",
            "llm_model": "llama3:latest",
        }

        self.drag_pos = QPoint()
        self._press_global_pos = QPoint()
        self._was_dragged = False
        self._is_dragging = False
        self._last_drag_point = QPoint()
        self._last_drag_time = 0.0

        self.vx = 0.0
        self.vy = 0.0
        self.pos_x = 0.0
        self.pos_y = 0.0
        self.physics_enabled = True
        self.gravity_mode = True
        self.bounce_flash_ticks = 0

        self.is_blinking = False
        self.zzz_phase = 0.0
        self.breath_phase = 0.0
        self.sound_enabled = True

        self.setWindowFlags(
            Qt.FramelessWindowHint |
            Qt.WindowStaysOnTopHint |
            Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(300, 295)

        screen = QApplication.primaryScreen().availableGeometry()
        start_x = screen.width() - 320
        start_y = screen.height() - 315
        self.move(start_x, start_y)
        self.pos_x = float(start_x)
        self.pos_y = float(start_y)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 10)
        layout.setSpacing(6)

        top_box = QWidget()
        top_box.setFixedHeight(114)
        top_layout = QVBoxLayout(top_box)
        top_layout.setContentsMargins(0, 0, 0, 0)

        self.speech_label = QLabel("Conectando ao cérebro...")
        self.speech_label.setWordWrap(True)
        self.speech_label.setAlignment(Qt.AlignCenter)
        self.speech_label.setStyleSheet("""
            QLabel {
                background-color: rgba(25, 28, 36, 235);
                color: #F5F7FA;
                border: 1px solid #3E4C59;
                border-radius: 12px;
                padding: 8px 12px;
                font-family: 'Segoe UI';
                font-size: 12px;
            }
        """)
        top_layout.addWidget(self.speech_label, alignment=Qt.AlignBottom)
        layout.addWidget(top_box, alignment=Qt.AlignTop)

        self.chat_input = QLineEdit()
        self.chat_input.setPlaceholderText("Fale com o Byte e aperte Enter...")
        self.chat_input.hide()
        self.chat_input.setStyleSheet("""
            QLineEdit {
                background-color: rgba(18, 20, 26, 240);
                color: #00E5FF;
                border: 1px solid #00E5FF;
                border-radius: 10px;
                padding: 6px 10px;
                font-family: 'Segoe UI';
                font-size: 11px;
            }
        """)
        self.chat_input.returnPressed.connect(self.submit_chat)
        layout.addWidget(self.chat_input, alignment=Qt.AlignBottom)

        self.hide_timer = QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(self.speech_label.hide)

        self.anim_timer = QTimer(self)
        self.anim_timer.timeout.connect(self._tick_frame)
        self.anim_timer.start(16)

        self.blink_timer = QTimer(self)
        self.blink_timer.timeout.connect(self._trigger_blink)
        self.blink_timer.start(4200)

        self.worker = WSWorker()
        self.worker.payload_received.connect(self.on_payload)
        self.worker.start()

    def _tick_frame(self):
        self.zzz_phase = (self.zzz_phase + 0.18) % 30.0
        self.breath_phase = (self.breath_phase + 0.06) % (2 * math.pi)
        if self.bounce_flash_ticks > 0:
            self.bounce_flash_ticks -= 1

        if self.physics_enabled and not self._is_dragging:
            speed = math.hypot(self.vx, self.vy)
            if speed > 0.25 or (self.gravity_mode and abs(self.vy) > 0.1):
                screen = QApplication.primaryScreen().availableGeometry()
                min_x = float(screen.left() - 55)
                max_x = float(screen.right() - 245)
                min_y = float(screen.top() - 125)
                max_y = float(screen.bottom() - 248)

                if self.gravity_mode:
                    self.vy += 0.65

                self.pos_x += self.vx
                self.pos_y += self.vy

                restitution = 0.74 if self.gravity_mode else 0.96
                hit_wall = False

                if self.pos_x <= min_x:
                    self.pos_x = min_x
                    self.vx = abs(self.vx) * restitution
                    hit_wall = True
                elif self.pos_x >= max_x:
                    self.pos_x = max_x
                    self.vx = -abs(self.vx) * restitution
                    hit_wall = True

                if self.pos_y <= min_y:
                    self.pos_y = min_y
                    self.vy = abs(self.vy) * restitution
                    hit_wall = True
                elif self.pos_y >= max_y:
                    self.pos_y = max_y
                    self.vy = -abs(self.vy) * restitution
                    self.vx *= 0.88
                    if abs(self.vy) < 1.8:
                        self.vy = 0.0
                    else:
                        hit_wall = True

                if not self.gravity_mode:
                    self.vx *= 0.996
                    self.vy *= 0.996

                if hit_wall and speed > 6.0:
                    self.bounce_flash_ticks = 14
                    play_sound_cue("chirp", enabled=self.sound_enabled)

                self.move(int(round(self.pos_x)), int(round(self.pos_y)))

        self.update()

    def _trigger_blink(self):
        if self.emotion not in ("sleeping", "tired"):
            self.is_blinking = True
            QTimer.singleShot(140, self._end_blink)

    def _end_blink(self):
        self.is_blinking = False

    def submit_chat(self):
        text = self.chat_input.text().strip()
        if text:
            self.speech_label.setText("Thinking..." if self.stats.get("language", "pt") == "en" else "Pensando...")
            self.speech_label.show()
            self.worker.send_event({"action": "user_chat", "text": text})
        self.chat_input.clear()
        self.chat_input.hide()

    def on_payload(self, data: dict):
        self.emotion = data.get("emotion", "idle")
        if "stats" in data and data["stats"]:
            self.stats.update(data["stats"])

        cue = data.get("sound_cue")
        if cue and self.emotion != "sleeping":
            play_sound_cue(cue, enabled=self.sound_enabled)

        speech = data.get("speech")
        if speech:
            self.speech_label.setText(speech)
            self.speech_label.show()
            self.hide_timer.start(9000)
        self.update()

    def _get_eye_offset(self) -> tuple[float, float]:
        if self.emotion == "sleeping":
            return (0.0, 0.0)
        if math.hypot(self.vx, self.vy) > 3.0:
            ang = math.atan2(self.vy, self.vx)
            return (math.cos(ang) * 6.0, math.sin(ang) * 5.0)

        cursor_pos = QCursor.pos()
        visor_center = self.mapToGlobal(QPoint(150, 185))
        dx = cursor_pos.x() - visor_center.x()
        dy = cursor_pos.y() - visor_center.y()
        dist = math.hypot(dx, dy)
        if dist < 1:
            return (0.0, 0.0)
        max_shift = 5.5
        return ((dx / dist) * max_shift, (dy / dist) * max_shift)

    def _draw_smooth_eye(self, painter: QPainter, cx: float, cy: float, color: QColor, active_emotion: str):
        painter.save()

        glow = QRadialGradient(cx, cy, 24)
        glow_c = QColor(color)
        glow_c.setAlpha(55)
        glow.setColorAt(0.0, glow_c)
        glow_c.setAlpha(0)
        glow.setColorAt(1.0, glow_c)
        painter.setBrush(QBrush(glow))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QRectF(cx - 24, cy - 24, 48, 48))

        eye_w = 27.0
        eye_h = 30.0
        breath_scale = 1.0 + 0.025 * math.sin(self.breath_phase)
        eye_h *= breath_scale

        if self.is_blinking or active_emotion in ("tired", "sleeping"):
            pen = QPen(color, 3.6, Qt.SolidLine, Qt.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            path = QPainterPath()
            path.moveTo(cx - 13, cy + 2)
            path.quadTo(cx, cy + 8, cx + 13, cy + 2)
            painter.drawPath(path)
            painter.restore()
            return

        if active_emotion == "happy":
            pen = QPen(color, 4.2, Qt.SolidLine, Qt.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            path = QPainterPath()
            path.moveTo(cx - 13, cy + 5)
            path.quadTo(cx, cy - 10, cx + 13, cy + 5)
            painter.drawPath(path)
            painter.restore()
            return

        if active_emotion == "alert":
            eye_w = 29.0
            eye_h = 34.0

        rect = QRectF(cx - eye_w / 2.0, cy - eye_h / 2.0, eye_w, eye_h)
        eye_path = QPainterPath()
        eye_path.addRoundedRect(rect, 11.5, 11.5)

        grad = QRadialGradient(cx - 4, cy - 6, eye_h * 0.9)
        grad.setColorAt(0.0, color.lighter(125))
        grad.setColorAt(0.75, color)
        grad.setColorAt(1.0, color.darker(120))

        painter.setBrush(QBrush(grad))
        painter.setPen(Qt.NoPen)
        painter.drawPath(eye_path)

        painter.setBrush(QBrush(QColor(255, 255, 255, 195)))
        painter.drawEllipse(QRectF(cx - eye_w * 0.28, cy - eye_h * 0.30, 6.2, 6.2))
        painter.setBrush(QBrush(QColor(255, 255, 255, 110)))
        painter.drawEllipse(QRectF(cx + eye_w * 0.12, cy + eye_h * 0.14, 3.0, 3.0))

        painter.restore()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        visor_x, visor_y, visor_w, visor_h = 60.0, 130.0, 180.0, 114.0
        visor_rect = QRectF(visor_x, visor_y, visor_w, visor_h)

        painter.setBrush(QBrush(QColor(16, 18, 24, 245)))
        border_color = QColor("#00E5FF") if self.bounce_flash_ticks > 0 else QColor("#3E4C59")
        painter.setPen(QPen(border_color, 2.0))
        painter.drawRoundedRect(visor_rect, 24.0, 24.0)

        ctx_raw = self.stats.get("context", "uso_geral")
        badge = CONTEXT_BADGES.get(ctx_raw, "SYS")
        mute_tag = "🔇" if not self.sound_enabled else ""
        painter.setPen(QPen(QColor("#7B8794")))
        painter.setFont(QFont("Consolas", 7, QFont.Bold))
        painter.drawText(int(visor_x + 13), int(visor_y + 16), f"BYTE [{badge}]{mute_tag}")

        spent = float(self.stats.get("daily_cost_usd", 0.0))
        budget = max(0.01, float(self.stats.get("daily_budget_usd", 5.0)))
        warn_ratio = float(self.stats.get("warning_percent", 80)) / 100.0
        ratio = spent / budget

        if ratio >= 0.95:
            finops_color = QColor("#FF5252")
        elif ratio >= warn_ratio:
            finops_color = QColor("#FFD54F")
        else:
            finops_color = QColor("#00E676")

        painter.setPen(QPen(finops_color))
        painter.drawText(int(visor_x + 104), int(visor_y + 16), f"${spent:.2f}/${budget:.2f}")

        active_emotion = "alert" if self.bounce_flash_ticks > 0 else self.emotion
        eye_color = EMOTION_COLORS.get(active_emotion, QColor("#00E5FF"))

        ox, oy = self._get_eye_offset()
        left_cx = 115.0 + ox
        right_cx = 185.0 + ox
        base_cy = 175.0 + oy

        self._draw_smooth_eye(painter, left_cx, base_cy, eye_color, active_emotion)
        self._draw_smooth_eye(painter, right_cx, base_cy, eye_color, active_emotion)

        if active_emotion == "sleeping":
            painter.setPen(QPen(QColor("#90A4AE")))
            painter.setFont(QFont("Consolas", 9, QFont.Bold))
            float_y = int(visor_y + 42 - (self.zzz_phase / 3.0))
            painter.drawText(int(visor_x + 142), float_y, "zZz")

        cpu = self.stats.get("cpu", 0)
        ram = self.stats.get("ram", 0)
        aff = self.stats.get("affinity", 50)
        tokens_str = format_tokens(int(self.stats.get("tokens_today", 0)))

        painter.setPen(QPen(QColor("#9AA5B1")))
        painter.setFont(QFont("Consolas", 7))
        painter.drawText(
            int(visor_x + 13),
            int(visor_y + 93),
            f"C:{cpu:.0f}% R:{ram:.0f}% ♥:{aff}% TOK:{tokens_str}"
        )

        bar_x = visor_x + 14.0
        bar_y = visor_y + 101.0
        bar_w = visor_w - 28.0
        bar_h = 4.0
        painter.setBrush(QBrush(QColor("#2D3748")))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(QRectF(bar_x, bar_y, bar_w, bar_h), 2.0, 2.0)

        fill_w = bar_w * min(1.0, ratio)
        if fill_w > 0:
            painter.setBrush(QBrush(finops_color))
            painter.drawRoundedRect(QRectF(bar_x, bar_y, fill_w, bar_h), 2.0, 2.0)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            global_pt = event.globalPosition().toPoint()
            self.drag_pos = global_pt - self.frameGeometry().topLeft()
            self._press_global_pos = global_pt
            self._last_drag_point = global_pt
            self._last_drag_time = time.perf_counter()
            self._was_dragged = False
            self._is_dragging = True
            self.vx = 0.0
            self.vy = 0.0

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.LeftButton:
            current_pos = event.globalPosition().toPoint()
            now = time.perf_counter()
            dt = max(0.008, now - self._last_drag_time)

            if (current_pos - self._press_global_pos).manhattanLength() > 5:
                self._was_dragged = True

            inst_vx = (current_pos.x() - self._last_drag_point.x()) / (dt * 60.0)
            inst_vy = (current_pos.y() - self._last_drag_point.y()) / (dt * 60.0)
            self.vx = max(-38.0, min(38.0, self.vx * 0.45 + inst_vx * 0.55))
            self.vy = max(-38.0, min(38.0, self.vy * 0.45 + inst_vy * 0.55))

            self._last_drag_point = current_pos
            self._last_drag_time = now

            new_top_left = current_pos - self.drag_pos
            self.pos_x = float(new_top_left.x())
            self.pos_y = float(new_top_left.y())
            self.move(new_top_left)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._is_dragging = False
            if (time.perf_counter() - self._last_drag_time) > 0.09:
                self.vx = 0.0
                self.vy = 0.0

            if not self._was_dragged and event.position().y() >= 130:
                self.vx = 0.0
                self.vy = 0.0
                self.worker.send_event({"action": "pet_click"})

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            if self.chat_input.isVisible():
                self.chat_input.hide()
            else:
                self.chat_input.show()
                self.chat_input.setFocus()

    def open_finops_dialog(self):
        dlg = FinOpsConfigDialog(self.stats, self)
        if dlg.exec() == QDialog.Accepted:
            self.worker.send_event({
                "action": "update_finops",
                "daily_budget_usd": dlg.budget_spin.value(),
                "spike_threshold_usd": dlg.spike_spin.value(),
                "warning_percent": dlg.warn_spin.value(),
            })

    def open_llm_dialog(self):
        dlg = LLMConfigDialog(self.stats, self)
        if dlg.exec() == QDialog.Accepted:
            payload = {
                "action": "update_llm",
                "llm_provider": dlg.provider_combo.currentText(),
                "llm_model": dlg.model_edit.text().strip(),
                "llm_base_url": dlg.base_url_edit.text().strip(),
            }
            if dlg.api_key_edit.text().strip():
                payload["llm_api_key"] = dlg.api_key_edit.text().strip()
            self.worker.send_event(payload)

    def contextMenuEvent(self, event):
        is_en = self.stats.get("language", "pt") == "en"
        menu = QMenu(self)
        act_chat = menu.addAction("Chat with Byte" if is_en else "Conversar com Byte")
        act_feed = menu.addAction("Give Treat (+Energy)" if is_en else "Dar Petisco (+Energia)")
        act_summary = menu.addAction("System & FinOps Summary" if is_en else "Pedir Resumo do Sistema")
        menu.addSeparator()
        act_llm_cfg = menu.addAction("Configure AI Brain..." if is_en else "Configurar C\u00e9rebro (IA)...")
        act_finops_cfg = menu.addAction("Configure FinOps..." if is_en else "Configurar FinOps...")
        act_finops_rst = menu.addAction("Reset Today's Spend ($0.00)" if is_en else "Zerar Gastos de Hoje ($0.00)")
        menu.addSeparator()
        lang_label = "Language: English [EN] (Switch to PT)" if is_en else "Idioma: Portugu\u00eas [PT] (Mudar p/ EN)"
        act_lang = menu.addAction(lang_label)
        if is_en:
            phys_label = "Bounce Physics: Gravity" if self.gravity_mode else "Bounce Physics: Space (DVD)"
            sound_label = "Sound: On" if self.sound_enabled else "Sound: Muted"
            act_close_label = "Close Byte"
        else:
            phys_label = "F\u00edsica de Quique: Gravidade" if self.gravity_mode else "F\u00edsica de Quique: Espacial (DVD)"
            sound_label = "Som: Ativado" if self.sound_enabled else "Som: Mudo"
            act_close_label = "Fechar Byte"
        act_phys = menu.addAction(phys_label)
        act_sound = menu.addAction(sound_label)
        menu.addSeparator()
        act_close = menu.addAction(act_close_label)

        chosen = menu.exec(event.globalPos())
        if chosen == act_chat:
            self.chat_input.setPlaceholderText("Talk to Byte..." if is_en else "Fale com o Byte...")
            self.chat_input.show()
            self.chat_input.setFocus()
        elif chosen == act_feed:
            self.worker.send_event({"action": "feed_pet"})
        elif chosen == act_summary:
            self.speech_label.setText("Analyzing system..." if is_en else "Analisando sistema...")
            self.speech_label.show()
            self.worker.send_event({"action": "ask_summary"})
        elif chosen == act_llm_cfg:
            self.open_llm_dialog()
        elif chosen == act_finops_cfg:
            self.open_finops_dialog()
        elif chosen == act_finops_rst:
            self.worker.send_event({"action": "reset_finops"})
        elif chosen == act_lang:
            new_lang = "pt" if is_en else "en"
            self.stats["language"] = new_lang
            self.worker.send_event({"action": "set_language", "language": new_lang})
        elif chosen == act_phys:
            self.gravity_mode = not self.gravity_mode
            if not self.gravity_mode:
                self.vx = 5.5
                self.vy = -4.5
        elif chosen == act_sound:
            self.sound_enabled = not self.sound_enabled
            self.update()
        elif chosen == act_close:
            self.close_pet()

    def close_pet(self):
        self.worker.terminate()
        self.worker.wait(500)
        QApplication.quit()
        sys.exit(0)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    pet = DesktopPetWindow()
    pet.show()

    signal.signal(signal.SIGINT, lambda *args: pet.close_pet())
    sigint_timer = QTimer()
    sigint_timer.start(200)
    sigint_timer.timeout.connect(lambda: None)

    sys.exit(app.exec())