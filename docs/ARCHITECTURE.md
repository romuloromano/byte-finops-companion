# Byte FinOps & AI Companion — Arquitetura Técnica (v1.0)

## 1. Visão Geral da Arquitetura
O **Byte** é um agente desktop *local-first* construído em Python que combina monitoramento de custos de Inteligência Artificial (FinOps em tempo real), telemetria de produtividade e interface reativa em 60 FPS.

- **Camada de Interface (`clients/desktop_pet.py` / `eula_dialog.py`)**: PySide6 / Qt6 com olhos vetoriais em 60 FPS, física de janela, alertas FinOps e modal de aceite LGPD.
- **Servidor Local (`main.py`)**: FastAPI / Uvicorn em `127.0.0.1:8000` com proxy OpenAI-compatible (`/v1/chat/completions`), ingestão de tokens (`/v1/telemetry/tokens`) e WebSocket (`/ws/pet`).
- **Motor FinOps e Estado (`core/finops.py` / `core/personality.py`)**: Cálculo de custos via `pricing.json` e persistência local em `pet_state.json`.
- **Cérebro IA Agnóstico (`core/brain.py`)**: Suporte a Ollama, OpenAI, Groq, DeepSeek, Gemini e OpenRouter com timeout de 60s e parser resiliente.
- **Cofre Seguro (`core/security.py`)**: Armazenamento da `llm_api_key` no Windows Credential Manager (`keyring`) e isolamento de rota com `X-Byte-Local-Token`.

## 2. Segurança e Privacidade (Privacy-First / LGPD)
- **Processamento Local**: Prompts, respostas e métricas permanecem na máquina do usuário; nenhum dado é enviado a servidores do desenvolvedor.
- **Cofre de Credenciais**: Chaves de API ficam exclusivamente no Windows Credential Manager via `keyring`, nunca em texto plano no `pet_state.json`.
- **Isolamento de Porta Local**: Endpoints HTTP locais exigem o cabeçalho `X-Byte-Local-Token` gerado em `byte_local.token`.

## 3. Como Conectar Agentes Externos ao Proxy FinOps
Qualquer cliente compatível com o SDK da OpenAI (Python, LangChain, CrewAI, n8n, Continue.dev) pode contabilizar tokens e custos no Byte apontando a `base_url` para `http://127.0.0.1:8000/v1`:

    from pathlib import Path
    from openai import OpenAI

    local_token = Path("byte_local.token").read_text(encoding="utf-8").strip()
    client = OpenAI(
        base_url="http://127.0.0.1:8000/v1",
        api_key="sua-chave-do-provedor",
        default_headers={"X-Byte-Local-Token": local_token},
    )