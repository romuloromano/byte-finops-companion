import ctypes
import json
from pathlib import Path
from ctypes import Structure, windll, c_uint, sizeof, byref
from datetime import datetime, date
import psutil


class LASTINPUTINFO(Structure):
    _fields_ = [
        ("cbSize", c_uint),
        ("dwTime", c_uint),
    ]


class SystemMonitor:
    def __init__(self, state_file: str = "pet_state.json"):
        self.state_path = Path(state_file)
        self.last_check_time = datetime.now()
        self.current_day = date.today().isoformat()
        self.daily_work_seconds = self._load_today_work_seconds()

    def _load_today_work_seconds(self) -> float:
        """Recupera o tempo ativo acumulado hoje do pet_state.json (se existir)."""
        if self.state_path.exists():
            try:
                data = json.loads(self.state_path.read_text(encoding="utf-8"))
                if data.get("work_date") == self.current_day:
                    return float(data.get("daily_work_seconds", 0.0))
            except Exception:
                pass
        return 0.0

    def _save_today_work_seconds(self):
        """Persiste o tempo acumulado do dia sem apagar os traços de personalidade."""
        data = {}
        if self.state_path.exists():
            try:
                data = json.loads(self.state_path.read_text(encoding="utf-8"))
            except Exception:
                data = {}
        data["work_date"] = self.current_day
        data["daily_work_seconds"] = round(self.daily_work_seconds, 1)
        self.state_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    def _get_idle_seconds(self) -> float:
        """Consulta a API nativa do Windows para medir o tempo sem input de mouse/teclado."""
        lii = LASTINPUTINFO()
        lii.cbSize = sizeof(LASTINPUTINFO)
        if windll.user32.GetLastInputInfo(byref(lii)):
            millis = windll.kernel32.GetTickCount() - lii.dwTime
            return max(0.0, millis / 1000.0)
        return 0.0

    def _get_active_window_title(self) -> str:
        """Captura o título da janela em foco no Windows via user32.dll."""
        hwnd = windll.user32.GetForegroundWindow()
        if not hwnd:
            return "Área de Trabalho"
        length = windll.user32.GetWindowTextLengthW(hwnd)
        if length == 0:
            return "Sistema / Sem título"
        buff = ctypes.create_unicode_buffer(length + 1)
        windll.user32.GetWindowTextW(hwnd, buff, length + 1)
        return buff.value

    def _classify_context(self, window_title: str, idle_sec: float) -> str:
        if idle_sec > 180:  # 3 minutos sem mexer no PC = pausa / ausente
            return "ausente_ou_pausa"
        title_lower = window_title.lower()
        if any(k in title_lower for k in ("visual studio code", "intellij", "pycharm", "powershell", "terminal", "cmd", "git")):
            return "programando"
        if any(k in title_lower for k in ("chrome", "edge", "firefox", "brave")):
            return "navegando_ou_pesquisando"
        if any(k in title_lower for k in ("teams", "slack", "whatsapp", "discord", "zoom", "meet")):
            return "comunicacao_ou_reuniao"
        return "uso_geral"

    def collect(self) -> dict:
        now = datetime.now()
        today_str = date.today().isoformat()

        # Vira o contador automaticamente se passou da meia-noite
        if today_str != self.current_day:
            self.current_day = today_str
            self.daily_work_seconds = 0.0

        elapsed = (now - self.last_check_time).total_seconds()
        self.last_check_time = now

        cpu = psutil.cpu_percent(interval=0.5)
        ram = psutil.virtual_memory().percent
        battery = psutil.sensors_battery()

        idle_sec = round(self._get_idle_seconds(), 1)
        active_window = self._get_active_window_title()
        context = self._classify_context(active_window, idle_sec)

        # Soma ao total do dia APENAS enquanto estiver ativo (idle < 3 min);
        # se estiver ausente, apenas pausa a contagem sem zerar o acumulado.
        if idle_sec < 180:
            self.daily_work_seconds += min(elapsed, 60)  # evita saltos irreais se o PC hibernar
            self._save_today_work_seconds()

        return {
            "timestamp": now.isoformat(),
            "cpu_percent": cpu,
            "ram_percent": ram,
            "battery_percent": battery.percent if battery else 100,
            "is_charging": battery.power_plugged if battery else True,
            "active_window": active_window[:80],
            "activity_context": context,
            "idle_seconds": idle_sec,
            "daily_work_minutes": round(self.daily_work_seconds / 60, 1),
            "unread_emails": 0,
            "pending_tasks": 0,
        }