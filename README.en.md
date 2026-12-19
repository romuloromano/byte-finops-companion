**[🇧🇷 Português](README.md)** | **[🇺🇸 English](README.en.md)**

# Byte — Local-First AI FinOps & Productivity Companion

**Byte** is a lightweight, reactive desktop companion (60 FPS) that monitors Artificial Intelligence costs in real time, acts as a local OpenAI-compatible proxy, and tracks your ergonomics while you work — all under a *privacy-first* (local) architecture.

---

## Key Features

* **Real-Time FinOps Radar:** Visual daily budget gauge on the display, usage alerts (80% and 100%), and instant detection of expensive calls (*spike detection*) based on `pricing.json`.
* **Local OpenAI-Compatible Proxy (`/v1/chat/completions`):** Connect external agents (Python, LangChain, CrewAI, n8n, Continue.dev) by pointing them to `http://127.0.0.1:8000/v1` to automatically track tokens and costs.
* **Agnostic AI Brain (BYOK):** Native support for local models via **Ollama** (zero API cost) and cloud providers (**OpenAI, Groq, DeepSeek, Google Gemini, OpenRouter**).
* **Security & Privacy (LGPD) by Design:**
  * API keys stored exclusively in the *Windows Credential Manager* via `keyring` (never in plain text).
  * Mandatory local authentication via the `X-Byte-Local-Token` header (`byte_local.token`).
  * Versioned EULA and Privacy Policy (LGPD) acceptance dialog on first launch.
* **Reactive 60 FPS Interface:** Expressive vector eyes in PySide6, window physics, adaptive personality, and break reminders based on the active window context.

---

## Architecture Overview

* `run_byte.pyw` — Desktop entry point (EULA validation + FastAPI server + Qt window).
* `main.py` — Local FastAPI/Uvicorn API (`127.0.0.1:8000`) and WebSocket (`/ws/pet`).
* `core/brain.py` — Agnostic LLM routing with a resilient parser.
* `core/security.py` — OS vault integration (`keyring`) and local token generation.
* `core/pricing.py` & `pricing.json` — Configurable cost catalog per 1M tokens.
* `clients/desktop_pet.py` & `clients/eula_dialog.py` — PySide6 GUI and privacy/LGPD modal.

---

## Running in Development

1. **Create and activate the virtual environment:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. **Install dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

3. **Run Byte:**
   ```powershell
   python run_byte.pyw
   ```