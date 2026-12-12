from core.security import save_api_key
import json
from datetime import datetime, date
from pathlib import Path
from core.pricing import PricingCatalog


class PersonalityEngine:
    def __init__(self, state_file: str = "pet_state.json"):
        self.state_path = Path(state_file)
        self.pricing = PricingCatalog()
        self.state = self._load_state()

    def _load_state(self) -> dict:
        now_iso = datetime.now().isoformat()
        today_str = date.today().isoformat()
        default_state = {
            "name": "Byte",
            "affinity": 50,
            "energy": 90,
            "dominant_traits": ["curioso", "prestativo"],
            "interaction_count": 0,
            "last_interaction": now_iso,
            "last_click_time": None,
            "last_feed_time": None,
            "last_chat_time": None,
            "last_decay_time": now_iso,
            "last_attention_alert": None,
            # Cérebro Agnóstico (LLM)
            "llm_provider": "ollama",
            "llm_model": "llama3:latest",
            "llm_base_url": "",
            "llm_api_key": "",
            # Campos e Configurações FinOps
            "finops_date": today_str,
            "daily_cost_usd": 0.0,
            "language": "pt",
            "daily_budget_usd": 5.0,
            "spike_threshold_usd": 0.25,
            "warning_percent": 80,
            "tokens_today": 0,
            "alert_80_sent": False,
            "alert_100_sent": False,
        }
        if self.state_path.exists():
            try:
                loaded = json.loads(self.state_path.read_text(encoding="utf-8"))
                default_state.update(loaded)
            except Exception:
                pass
        self._check_finops_rollover(default_state)
        return default_state

    def _check_finops_rollover(self, state_dict: dict):
        today_str = date.today().isoformat()
        if state_dict.get("finops_date") != today_str:
            state_dict["finops_date"] = today_str
            state_dict["daily_cost_usd"] = 0.0
            state_dict["tokens_today"] = 0
            state_dict["alert_80_sent"] = False
            state_dict["alert_100_sent"] = False

    def reload_from_disk(self):
        if self.state_path.exists():
            try:
                loaded = json.loads(self.state_path.read_text(encoding="utf-8"))
                self.state.update(loaded)
                self._check_finops_rollover(self.state)
            except Exception:
                pass

    def save(self):
        disk_data = {}
        if self.state_path.exists():
            try:
                disk_data = json.loads(self.state_path.read_text(encoding="utf-8"))
            except Exception:
                disk_data = {}
        disk_data.update(self.state)
        self.state_path.write_text(json.dumps(disk_data, indent=2, ensure_ascii=False), encoding="utf-8")

    def _seconds_since(self, iso_str: str | None) -> float:
        if not iso_str:
            return 999999.0
        try:
            return (datetime.now() - datetime.fromisoformat(iso_str)).total_seconds()
        except Exception:
            return 999999.0

    def register_token_usage(
        self,
        provider: str,
        model: str,
        input_tokens: int,
        output_tokens: int,
        cost_usd: float | None = None,
    ) -> dict:
        self.reload_from_disk()
        in_tok = max(0, int(input_tokens))
        out_tok = max(0, int(output_tokens))
        total_req_tokens = in_tok + out_tok

        # Calcula custo automaticamente pelo catálogo se cost_usd não for informado
        if cost_usd is None or float(cost_usd) <= 0.0:
            effective_cost = self.pricing.estimate_cost_usd(provider, model, in_tok, out_tok)
        else:
            effective_cost = float(cost_usd)

        self.state["tokens_today"] = int(self.state.get("tokens_today", 0)) + total_req_tokens
        self.state["daily_cost_usd"] = round(float(self.state.get("daily_cost_usd", 0.0)) + effective_cost, 6)

        budget = max(0.01, float(self.state.get("daily_budget_usd", 5.0)))
        spike_limit = max(0.01, float(self.state.get("spike_threshold_usd", 0.25)))
        warn_ratio = max(0.10, min(0.99, float(self.state.get("warning_percent", 80)) / 100.0))

        spent = self.state["daily_cost_usd"]
        ratio = spent / budget

        alert_level = "normal"
        speech = None
        sound_cue = "none"
        emotion = "focused"

        is_en = self.state.get("language", "pt") == "en"
        if ratio >= 1.0 and not self.state.get("alert_100_sent", False):
            self.state["alert_100_sent"] = True
            alert_level = "critical"
            emotion = "alert"
            sound_cue = "alert_urgent"
            speech = (
                f"FINOPS ALERT! Daily budget exceeded: ${spent:.2f} / ${budget:.2f} ({provider}/{model})."
                if is_en
                else f"ALERTA FINOPS! Or\u00e7amento di\u00e1rio estourado: ${spent:.2f} / ${budget:.2f} ({provider}/{model})."
            )
        elif ratio >= warn_ratio and not self.state.get("alert_80_sent", False):
            self.state["alert_80_sent"] = True
            alert_level = "warning"
            emotion = "curious"
            sound_cue = "alert_soft"
            speech = (
                f"Warning: {ratio*100:.0f}% of daily budget used (${spent:.2f}/${budget:.2f})."
                if is_en
                else f"Aten\u00e7\u00e3o: voc\u00ea j\u00e1 consumiu {ratio*100:.0f}% do teto di\u00e1rio (${spent:.2f}/${budget:.2f})."
            )
        elif effective_cost >= spike_limit:
            alert_level = "spike"
            emotion = "alert"
            sound_cue = "alert_soft"
            speech = (
                f"Spend spike! +${effective_cost:.2f} ({total_req_tokens:,} tok) on {model}."
                if is_en
                else f"Pico de gasto! +${effective_cost:.2f} ({total_req_tokens:,} tok) em {model}."
            )

        self.save()
        return {
            "alert_level": alert_level,
            "emotion": emotion,
            "speech": speech,
            "sound_cue": sound_cue,
            "cost_recorded_usd": effective_cost,
            "daily_cost_usd": spent,
            "daily_budget_usd": budget,
            "tokens_today": self.state["tokens_today"],
            "budget_ratio": round(ratio, 3),
        }

    def set_language(self, lang: str) -> str:
        self.reload_from_disk()
        normalized = "en" if str(lang).strip().lower().startswith("en") else "pt"
        self.state["language"] = normalized
        self.save()
        return normalized

    def update_finops_config(
        self,
        daily_budget_usd: float | None = None,
        spike_threshold_usd: float | None = None,
        warning_percent: int | None = None,
    ) -> dict:
        self.reload_from_disk()
        if daily_budget_usd is not None:
            self.state["daily_budget_usd"] = round(max(0.10, float(daily_budget_usd)), 2)
        if spike_threshold_usd is not None:
            self.state["spike_threshold_usd"] = round(max(0.01, float(spike_threshold_usd)), 2)
        if warning_percent is not None:
            self.state["warning_percent"] = max(10, min(99, int(warning_percent)))

        budget = self.state["daily_budget_usd"]
        warn_ratio = self.state["warning_percent"] / 100.0
        ratio = self.state["daily_cost_usd"] / budget

        if ratio < warn_ratio:
            self.state["alert_80_sent"] = False
        if ratio < 1.0:
            self.state["alert_100_sent"] = False

        self.save()
        return {
            "daily_budget_usd": self.state["daily_budget_usd"],
            "spike_threshold_usd": self.state["spike_threshold_usd"],
            "warning_percent": self.state["warning_percent"],
        }

    def update_llm_config(
        self,
        llm_provider: str | None = None,
        llm_model: str | None = None,
        llm_base_url: str | None = None,
        llm_api_key: str | None = None,
    ) -> dict:
        self.reload_from_disk()
        if llm_provider is not None:
            self.state["llm_provider"] = llm_provider.strip().lower()
        if llm_model is not None:
            self.state["llm_model"] = llm_model.strip()
        if llm_base_url is not None:
            self.state["llm_base_url"] = llm_base_url.strip()
        if llm_api_key is not None:
            save_api_key(llm_api_key.strip()); self.state.pop("llm_api_key", None)
        self.save()
        return {
            "llm_provider": self.state["llm_provider"],
            "llm_model": self.state["llm_model"],
            "llm_base_url": self.state["llm_base_url"],
        }

    def reset_finops_today(self):
        self.reload_from_disk()
        self.state["finops_date"] = date.today().isoformat()
        self.state["daily_cost_usd"] = 0.0
        self.state["tokens_today"] = 0
        self.state["alert_80_sent"] = False
        self.state["alert_100_sent"] = False
        self.save()

    def register_interaction(self, interaction_type: str) -> tuple[bool, str]:
        self.reload_from_disk()
        is_en = self.state.get("language", "pt") == "en"
        now_iso = datetime.now().isoformat()
        self.state["interaction_count"] += 1
        self.state["last_interaction"] = now_iso

        if interaction_type == "pet_click":
            if int(self.state["affinity"]) >= 100:
                self.save()
                return False, (
                    "Affinity is already maxed out (\u2665100%)!"
                    if is_en
                    else "Afinidade j\u00e1 est\u00e1 no m\u00e1ximo (\u2665100%)!"
                )
            if self._seconds_since(self.state.get("last_click_time")) < 60:
                self.save()
                return False, (
                    f"Hehe! You just petted me a moment ago (\u2665{self.state['affinity']}%)."
                    if is_en
                    else f"Hehe! J\u00e1 ganhei carinho agora pouco (\u2665{self.state['affinity']}%)."
                )
            self.state["last_click_time"] = now_iso
            self.state["affinity"] = min(100, int(self.state["affinity"]) + 1)

        elif interaction_type == "feed_pet":
            if self._seconds_since(self.state.get("last_feed_time")) < 300:
                self.state["energy"] = min(100, int(self.state["energy"]) + 5)
                self.save()
                return False, (
                    f"I'm still full from the last treat! (\u2665{self.state['affinity']}%)"
                    if is_en
                    else f"Ainda estou satisfeito do \u00faltimo petisco! (\u2665{self.state['affinity']}%)"
                )
            self.state["last_feed_time"] = now_iso
            self.state["affinity"] = min(100, int(self.state["affinity"]) + 5)
            self.state["energy"] = min(100, int(self.state["energy"]) + 15)

        elif interaction_type == "user_chat":
            if self._seconds_since(self.state.get("last_chat_time")) < 120:
                self.save()
                return False, ""
            self.state["last_chat_time"] = now_iso
            self.state["affinity"] = min(100, int(self.state["affinity"]) + 3)

        self._evolve_traits()
        self.save()
        msg = (
            f"Affinity increased to {self.state['affinity']}%!"
            if is_en
            else f"Afinidade subiu para {self.state['affinity']}%!"
        )
        return True, msg

    def apply_time_decay(self, is_user_active: bool) -> dict:
        self.reload_from_disk()
        if not is_user_active:
            self.state["last_decay_time"] = datetime.now().isoformat()
            self.save()
            return {"decayed": False, "needs_attention": False}

        secs_without_interaction = self._seconds_since(self.state.get("last_interaction"))
        secs_since_last_decay = self._seconds_since(self.state.get("last_decay_time"))

        decayed = False
        if secs_without_interaction > 1200 and secs_since_last_decay >= 600:
            self.state["affinity"] = max(0, int(self.state["affinity"]) - 1)
            self.state["energy"] = max(10, int(self.state["energy"]) - 1)
            self.state["last_decay_time"] = datetime.now().isoformat()
            self._evolve_traits()
            self.save()
            decayed = True

        needs_attention = (
            int(self.state["affinity"]) <= 25
            and self._seconds_since(self.state.get("last_attention_alert")) >= 900
        )
        if needs_attention:
            self.state["last_attention_alert"] = datetime.now().isoformat()
            self.save()

        return {
            "decayed": decayed,
            "needs_attention": needs_attention,
            "mins_without_interaction": round(secs_without_interaction / 60, 1),
        }

    def _evolve_traits(self):
        traits = set(self.state["dominant_traits"])
        if self.state["affinity"] >= 75:
            traits.add("protetor")
            traits.discard("carente")
        elif self.state["affinity"] <= 25:
            traits.add("carente")
            traits.discard("protetor")
        else:
            traits.discard("carente")
        self.state["dominant_traits"] = list(traits)

    def get_system_prompt(self, long_term_memories: str = "") -> str:
        is_en = self.state.get("language", "pt") == "en"
        traits = ", ".join(self.state["dominant_traits"])
        spent = self.state.get("daily_cost_usd", 0.0)
        budget = self.state.get("daily_budget_usd", 5.0)
        if is_en:
            return (
                f"You are {self.state['name']}, a desktop virtual companion and AI FinOps guardian.\n"
                f"Current traits: {traits}.\n"
                f"Affinity: {self.state['affinity']}/100 | Energy: {self.state['energy']}/100.\n"
                f"AI spend today: ${spent:.2f} of ${budget:.2f} ({self.state.get('tokens_today', 0)} tokens).\n"
                f"User context: {long_term_memories}\n"
                "Rules: Always reply strictly in English. Be concise (max 115 chars in 'speech')."
            )
        return (
            f"Voc\u00ea \u00e9 {self.state['name']}, um mascote digital de desktop e guardi\u00e3o FinOps de IA.\n"
            f"Tra\u00e7os atuais: {traits}.\n"
            f"Afinidade: {self.state['affinity']}/100 | Energia: {self.state['energy']}/100.\n"
            f"Gasto de IA hoje: ${spent:.2f} de ${budget:.2f} ({self.state.get('tokens_today', 0)} tokens).\n"
            f"Contexto do usu\u00e1rio: {long_term_memories}\n"
            "Regras: Responda sempre em Portugu\u00eas. Seja conciso (m\u00e1x 115 caracteres no campo 'speech')."
        )
