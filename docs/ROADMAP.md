# Byte — Roadmap & Ecossistema (Software + Hardware)

O **Byte Desktop** é distribuído como projeto aberto (*open-source*, licença MIT) para ajudar desenvolvedores e equipes de IA a monitorar custos de tokens em tempo real com privacidade local.

---

## Evolução do Projeto

### v1.0 — Lançamento Público (Atual)

* Proxy local OpenAI-compatible (`/v1/chat/completions`) com contabilização automática via `pricing.json`.
* Roteamento agnóstico entre LLMs locais (**Ollama**) e provedores em nuvem (OpenAI, Groq, DeepSeek, Gemini, OpenRouter).
* Cofre de credenciais nativo via *Windows Credential Manager* (`keyring`) e isolamento por token local (`X-Byte-Local-Token`).
* Interface vetorial reativa em 60 FPS (PySide6) com lembretes ergonômicos baseados no contexto da janela ativa.

### v1.1 — Próximos Passos (Software)

* Suporte a streaming SSE (`/v1/chat/completions` com `stream=True`) contabilizando tokens em tempo real.
* Exportação de relatórios semanais de consumo FinOps em CSV/JSON.
* Perfis customizáveis de alertas de orçamento por projeto.

---

## Ecossistema Físico: Byte Pocket (Hardware Companion)

Em paralelo à edição desktop aberta, está em desenvolvimento o **Byte Pocket** — um companheiro físico de mesa baseado em **ESP32-S3**, visor OLED, sensores de movimento/luminosidade e case colecionável impresso em 3D.

* **Proposta:** Tirar os alertas de produtividade e o companheiro de IA da tela do computador para um dispositivo físico dedicado na mesa.
* **Arquitetura Híbrida:** Execução leve embarcada com conexão opcional a modelos locais (Ollama) ou APIs configuradas pelo próprio usuário.
