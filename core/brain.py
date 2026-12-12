import json
import urllib.request
from datetime import datetime
from core.schema import PetDisplayPayload
from core.security import get_api_key

PROVIDER_PRESETS = {
    "ollama": "http://127.0.0.1:11434/v1",
    "openai": "https://api.openai.com/v1",
    "groq": "https://api.groq.com/openai/v1",
    "deepseek": "https://api.deepseek.com/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
}

VALID_EMOTIONS = {"idle", "happy", "curious", "alert", "tired", "focused", "grumpy", "sleeping"}
VALID_SOUND_CUES = {"none", "chirp", "alert_soft", "alert_urgent", "snore"}


class PetBrain:
    def __init__(self, personality_engine=None):
        self.personality = personality_engine

    def _get_llm_config(self) -> dict:
        if self.personality:
            self.personality.reload_from_disk()
            st = self.personality.state
            provider = st.get("llm_provider", "ollama").lower()
            raw_url = (st.get("llm_base_url") or "").strip()
            base_url = raw_url or PROVIDER_PRESETS.get(provider, PROVIDER_PRESETS["ollama"])
            base_url = base_url.rstrip("/")
            if base_url.endswith("/chat/completions"):
                base_url = base_url[: -len("/chat/completions")]
            return {
                "provider": provider,
                "base_url": base_url,
                "model": st.get("llm_model", "llama3:latest"),
                "api_key": get_api_key(),
            }
        return {
            "provider": "ollama",
            "base_url": "http://127.0.0.1:11434/v1",
            "model": "llama3:latest",
            "api_key": "",
        }

    def _call_chat_completion(self, sys_prompt: str, user_prompt: str, cfg: dict) -> str:
        url = f"{cfg['base_url']}/chat/completions"
        body = {
            "model": cfg["model"],
            "messages": [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.6,
            "max_tokens": 180,
        }
        headers = {"Content-Type": "application/json"}
        if cfg.get("api_key"):
            headers["Authorization"] = f"Bearer {cfg['api_key']}"

        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
            return raw["choices"][0]["message"]["content"].strip()

    def _generate_with_fallback(self, sys_prompt: str, user_prompt: str) -> str:
        cfg = self._get_llm_config()
        try:
            return self._call_chat_completion(sys_prompt, user_prompt, cfg)
        except Exception as primary_err:
            if cfg["provider"] != "ollama":
                try:
                    fallback_cfg = {
                        "provider": "ollama",
                        "base_url": "http://127.0.0.1:11434/v1",
                        "model": "llama3:latest",
                        "api_key": "",
                    }
                    return self._call_chat_completion(sys_prompt, user_prompt, fallback_cfg)
                except Exception:
                    pass
            raise primary_err

    def _parse_response(self, text: str, default_emotion: str = "idle") -> PetDisplayPayload:
        clean = text.strip()
        if "```" in clean:
            clean = clean.replace("```json", "").replace("```", "").strip()
        try:
            data = json.loads(clean)
            raw_emotion = str(data.get("emotion") or default_emotion).lower().strip()
            emotion = raw_emotion if raw_emotion in VALID_EMOTIONS else default_emotion

            raw_cue = str(data.get("sound_cue") or "none").lower().strip()
            sound_cue = raw_cue if raw_cue in VALID_SOUND_CUES else "none"

            speech_val = data.get("speech")
            speech = str(speech_val)[:120] if speech_val else clean[:120]

            return PetDisplayPayload(
                timestamp=datetime.now().isoformat(),
                emotion=emotion,
                animation_id=str(data.get("animation_id") or "idle"),
                speech=speech,
                sound_cue=sound_cue,
            )
        except Exception:
            return PetDisplayPayload(
                timestamp=datetime.now().isoformat(),
                emotion=default_emotion,
                animation_id="idle",
                speech=clean[:120],
                sound_cue="none",
            )

    def think(self, sys_prompt: str, env_data: dict) -> PetDisplayPayload:
        if env_data.get("idle_seconds", 0) >= 300:
            return PetDisplayPayload(
                timestamp=datetime.now().isoformat(),
                emotion="sleeping",
                animation_id="sleep",
                speech=None,
                sound_cue="none",
            )

        json_instruction = (
            sys_prompt
            + '\nResponda APENAS um JSON válido com chaves: "emotion" (idle, happy, curious, alert, focused, tired), '
              '"speech" (frase curta em pt-BR até 110 chars) e "sound_cue" ("none" ou "chirp").'
        )
        user_msg = (
            f"Telemetria atual: CPU {env_data.get('cpu_percent', 0)}%, "
            f"RAM {env_data.get('ram_percent', 0)}%, "
            f"Contexto: {env_data.get('activity_context', 'uso_geral')}, "
            f"Minutos trabalhados hoje: {env_data.get('daily_work_minutes', 0)}. "
            "Faça um comentário breve e útil."
        )
        try:
            raw_text = self._generate_with_fallback(json_instruction, user_msg)
            return self._parse_response(raw_text, default_emotion="focused")
        except Exception:
            return PetDisplayPayload(
                timestamp=datetime.now().isoformat(),
                emotion="idle",
                animation_id="idle",
                speech=None,
                sound_cue="none",
            )

    def reply_to_user(self, sys_prompt: str, user_text: str, env_data: dict) -> PetDisplayPayload:
        prompt = (
            sys_prompt
            + "\nResponda diretamente ao dono em português, de forma amigável e objetiva (máximo 115 caracteres)."
        )
        try:
            raw_text = self._generate_with_fallback(prompt, user_text)
            return self._parse_response(raw_text, default_emotion="happy")
        except Exception as e:
            return PetDisplayPayload(
                timestamp=datetime.now().isoformat(),
                emotion="alert",
                animation_id="alert",
                speech=f"Erro no provedor LLM: {str(e)[:75]}",
                sound_cue="alert_soft",
            )