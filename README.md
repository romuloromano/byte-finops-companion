**[🇧🇷 Português](README.md)** | **[🇺🇸 English](README.en.md)**

# Byte — Local-First AI FinOps & Productivity Companion

**Byte** é um companheiro desktop leve e reativo (60 FPS) que monitora custos de Inteligência Artificial em tempo real, atua como proxy local compatível com o padrão OpenAI e acompanha sua ergonomia durante o trabalho — tudo sob arquitetura *privacy-first* (local).

---

## Principais Recursos

* **Radar FinOps em Tempo Real:** Medidor visual de orçamento diário no visor, alertas de consumo (80% e 100%) e detecção imediata de chamadas caras (*spike detection*) com base em `pricing.json`.
* **Proxy Local OpenAI-Compatible (`/v1/chat/completions`):** Conecte agentes externos (Python, LangChain, CrewAI, n8n, Continue.dev) apontando para `http://127.0.0.1:8000/v1` para contabilizar tokens e custos automaticamente.
* **Cérebro IA Agnóstico (BYOK):** Suporte nativo a modelos locais via **Ollama** (sem custo de API) e provedores em nuvem (**OpenAI, Groq, DeepSeek, Google Gemini, OpenRouter**).
* **Segurança & Conformidade LGPD por Design:**
  * Chaves de API armazenadas exclusivamente no *Windows Credential Manager* via `keyring` (nunca em texto plano).
  * Autenticação local obrigatória via cabeçalho `X-Byte-Local-Token` (`byte_local.token`).
  * Termo de aceite EULA e Política de Privacidade (LGPD) versionados na primeira execução.
* **Interface Reativa 60 FPS:** Olhos vetoriais expressivos em PySide6, física de janela, personalidade adaptativa e lembretes de pausa baseados no contexto da janela ativa.

---

## Arquitetura Resumida

* `run_byte.pyw` — Ponto de entrada desktop (validação EULA + servidor FastAPI + janela Qt).
* `main.py` — API local FastAPI/Uvicorn (`127.0.0.1:8000`) e WebSocket (`/ws/pet`).
* `core/brain.py` — Roteamento agnóstico de LLMs com parser resiliente.
* `core/security.py` — Integração com o cofre do SO (`keyring`) e geração do token local.
* `core/pricing.py` & `pricing.json` — Catálogo configurável de custos por 1M de tokens.
* `clients/desktop_pet.py` & `clients/eula_dialog.py` — Interface gráfica PySide6 e modal LGPD.

---

## Como Executar em Desenvolvimento

1. **Crie e ative o ambiente virtual:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. **Instale as dependências:**
   ```powershell
   pip install -r requirements.txt
   ```

3. **Execute o Byte:**
   ```powershell
   python run_byte.pyw
   ```