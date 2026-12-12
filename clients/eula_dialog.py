import json
from datetime import datetime
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QLabel, QTextBrowser, QCheckBox,
    QHBoxLayout, QPushButton
)

CURRENT_EULA_VERSION = "1.0"
STATE_FILE = Path("pet_state.json")

EULA_HTML = """
<h3 style="color:#00E5FF; margin-top:0;">Termo de Licença de Uso (EULA) e Política de Privacidade (LGPD)</h3>
<p><b>Versão 1.0 • Byte FinOps &amp; AI Companion</b></p>

<p><b>1. Privacidade por Design (LGPD — Lei nº 13.709/2018):</b><br>
O Byte opera sob arquitetura <i>local-first</i>. Seus prompts, respostas de modelos de IA e chaves de acesso <b>nunca são transmitidos</b> para servidores do desenvolvedor. As chaves de API são armazenadas exclusivamente no cofre criptografado do seu sistema operacional (<i>Windows Credential Manager</i>).</p>

<p><b>2. Telemetria e Dados Locais:</b><br>
Para exibir alertas de produtividade e consumo, o software processa localmente métricas de hardware (CPU/RAM), categoria genérica de janela ativa e metadados numéricos de tokens. Esses registros ficam salvos apenas no arquivo local <code>pet_state.json</code>.</p>

<p><b>3. Caráter Estimativo das Métricas FinOps:</b><br>
Os valores em dólares (USD) e alertas de orçamento exibidos pelo Byte são <b>estimativas auxiliares</b> baseadas no arquivo local <code>pricing.json</code>. Eles não substituem o faturamento oficial dos provedores (OpenAI, Anthropic, Google, Groq, DeepSeek, OpenRouter). Recomendamos configurar limites rígidos de faturamento diretamente no painel de cada provedor.</p>

<p><b>4. Propriedade Intelectual e Componentes de Terceiros:</b><br>
Este software utiliza bibliotecas de código aberto licenciadas sob LGPLv3 (PySide6/Qt) e MIT (FastAPI, Uvicorn, Pydantic), conforme detalhado em <code>LICENSES.txt</code>.</p>
"""


def is_eula_accepted() -> bool:
    if not STATE_FILE.exists():
        return False
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return data.get("eula_accepted_version") == CURRENT_EULA_VERSION
    except Exception:
        return False


def record_eula_acceptance() -> None:
    data = {}
    if STATE_FILE.exists():
        try:
            data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    data["eula_accepted_version"] = CURRENT_EULA_VERSION
    data["eula_accepted_at"] = datetime.now().isoformat()
    STATE_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


class EulaDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Byte • Termo de Aceite e Privacidade (LGPD)")
        self.setWindowFlags(self.windowFlags() | Qt.WindowStaysOnTopHint)
        self.setMinimumSize(500, 420)
        self.setStyleSheet("""
            QDialog { background-color: #161922; color: #F5F7FA; font-family: 'Segoe UI'; }
            QTextBrowser {
                background-color: #1E2330; color: #E4E7EB;
                border: 1px solid #3E4C59; border-radius: 8px; padding: 10px;
                font-size: 12px;
            }
            QCheckBox { color: #CBD2D9; font-size: 12px; spacing: 8px; }
            QPushButton {
                background-color: #2B3242; color: #F5F7FA;
                border: 1px solid #3E4C59; border-radius: 6px; padding: 6px 16px;
                font-weight: bold;
            }
            QPushButton:enabled:hover { border-color: #00E5FF; color: #00E5FF; }
            QPushButton:disabled { color: #616E7C; border-color: #2D3748; }
        """)

        layout = QVBoxLayout(self)

        header = QLabel("Bem-vindo ao Byte! Antes de iniciar, leia e aceite os termos abaixo:")
        header.setStyleSheet("color: #CBD2D9; font-size: 13px; font-weight: bold;")
        layout.addWidget(header)

        browser = QTextBrowser()
        browser.setHtml(EULA_HTML)
        layout.addWidget(browser)

        self.agree_check = QCheckBox("Li e concordo com os Termos de Uso (EULA) e a Política de Privacidade (LGPD).")
        layout.addWidget(self.agree_check)

        btn_row = QHBoxLayout()
        btn_row.addStretch()

        self.decline_btn = QPushButton("Recusar e Sair")
        self.accept_btn = QPushButton("Continuar")
        self.accept_btn.setEnabled(False)

        self.agree_check.toggled.connect(self.accept_btn.setEnabled)
        self.decline_btn.clicked.connect(self.reject)
        self.accept_btn.clicked.connect(self._on_accept)

        btn_row.addWidget(self.decline_btn)
        btn_row.addWidget(self.accept_btn)
        layout.addLayout(btn_row)

    def _on_accept(self):
        record_eula_acceptance()
        self.accept()


def ensure_eula_accepted() -> bool:
    if is_eula_accepted():
        return True
    dlg = EulaDialog()
    return dlg.exec() == QDialog.Accepted