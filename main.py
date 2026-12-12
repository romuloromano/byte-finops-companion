import os
from fastapi import Header, HTTPException
from core.security import get_or_create_local_token
import asyncio
import json
import urllib.request
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional
from fastapi import FastAPI, Depends, WebSocket, WebSocketDisconnect, Request, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from core.schema import PetDisplayPayload
from core.personality import PersonalityEngine
from core.brain import PetBrain, PROVIDER_PRESETS
from sensors.system_monitor import SystemMonitor
from transport.ws_manager import ConnectionManager

manager = ConnectionManager()
personality = PersonalityEngine()
brain = PetBrain(personality_engine=personality)
monitor = SystemMonitor()


class TokenUsageEvent(BaseModel):
    provider: str = Field(..., examples=["openai", "anthropic", "gemini", "ollama"])
    model: str = Field(..., examples=["gpt-4o", "claude-3-7-sonnet", "gemini-2.5-pro"])
    input_tokens: int = Field(0, ge=0)
    output_tokens: int = Field(0, ge=0)
    cost_usd: Optional[float] = Field(None, ge=0.0)
    project: Optional[str] = None


class FinOpsConfigEvent(BaseModel):
    daily_budget_usd: Optional[float] = Field(None, gt=0.0)
    spike_threshold_usd: Optional[float] = Field(None, gt=0.0)
    warning_percent: Optional[int] = Field(None, ge=10, le=99)


class LLMConfigEvent(BaseModel):
    llm_provider: Optional[str] = None
    llm_model: Optional[str] = None
    llm_base_url: Optional[str] = None
    llm_api_key: Optional[str] = None


def enrich_stats(payload: PetDisplayPayload, env_data: dict) -> PetDisplayPayload:
    payload.stats["energy"] = personality.state["energy"]
    payload.stats["affinity"] = personality.state["affinity"]
    payload.stats["unread_emails"] = env_data.get("unread_emails", 0)
    payload.stats["pending_tasks"] = env_data.get("pending_tasks", 0)
    payload.stats["cpu"] = env_data.get("cpu_percent", 0)
    payload.stats["ram"] = env_data.get("ram_percent", 0)
    payload.stats["work_mins"] = env_data.get("daily_work_minutes", 0)
    payload.stats["context"] = env_data.get("activity_context", "uso_geral")
    # FinOps & LLM
    payload.stats["daily_cost_usd"] = personality.state.get("daily_cost_usd", 0.0)
    payload.stats["daily_budget_usd"] = personality.state.get("daily_budget_usd", 5.0)
    payload.stats["spike_threshold_usd"] = personality.state.get("spike_threshold_usd", 0.25)
    payload.stats["warning_percent"] = personality.state.get("warning_percent", 80)
    payload.stats["tokens_today"] = personality.state.get("tokens_today", 0)
    payload.stats["llm_provider"] = personality.state.get("llm_provider", "ollama")
    payload.stats["llm_model"] = personality.state.get("llm_model", "llama3:latest")
    payload.stats["language"] = personality.state.get("language", "pt")
    return payload


async def pet_lifecycle_loop():
    await asyncio.sleep(3)
    last_spontaneous_speech = 0.0
    speech_cooldown_seconds = 600

    while True:
        try:
            env_data = monitor.collect()
            is_active = env_data.get("idle_seconds", 0) < 180
            decay_info = personality.apply_time_decay(is_user_active=is_active)
            env_data.update(decay_info)

            now = asyncio.get_running_loop().time()
            should_speak = is_active and (
                last_spontaneous_speech == 0.0
                or (now - last_spontaneous_speech) >= speech_cooldown_seconds
            )

            if should_speak:
                is_en = personality.state.get("language", "pt") == "en"
                ctx = env_data.get("activity_context", "general_use" if is_en else "uso_geral")
                mem_ctx = (
                    f"Current usage context: {ctx}. The user tracks AI costs (FinOps) and ergonomics."
                    if is_en
                    else f"Contexto atual de uso: {ctx}. O usu\u00e1rio acompanha custos de IA (FinOps) e ergonomia."
                )
                sys_prompt = personality.get_system_prompt(long_term_memories=mem_ctx)
                payload: PetDisplayPayload = await asyncio.to_thread(
                    brain.think, sys_prompt, env_data
                )
                last_spontaneous_speech = now
            else:
                payload = PetDisplayPayload(
                    emotion="sleeping" if not is_active else "idle",
                    speech="",
                    sound_cue="none",
                )

            payload = enrich_stats(payload, env_data)
            await manager.broadcast(payload.model_dump_json())
        except Exception as e:
            print(f"[ERRO LOOP] {e}")

        await asyncio.sleep(30)

@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(pet_lifecycle_loop())
    yield
    task.cancel()


LOCAL_AUTH_TOKEN = get_or_create_local_token()


def verify_local_token(x_byte_local_token: str | None = Header(default=None)):
    if os.getenv("BYTE_DISABLE_LOCAL_AUTH") == "1":
        return
    if x_byte_local_token != LOCAL_AUTH_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid or missing X-Byte-Local-Token")

app = FastAPI(title="Byte AI & FinOps Core", lifespan=lifespan)


@app.post("/v1/chat/completions", dependencies=[Depends(verify_local_token)])
async def agnostic_openai_proxy(request: Request):
    """Proxy transparente OpenAI-Compatible: repassa a requisição e contabiliza tokens/custo automaticamente."""
    body = await request.json()
    auth_header = request.headers.get("Authorization", "")
    provider_header = request.headers.get("X-Byte-Provider", "").lower()

    personality.reload_from_disk()
    provider = provider_header or personality.state.get("llm_provider", "ollama")
    base_url = request.headers.get("X-Byte-Base-Url") or PROVIDER_PRESETS.get(provider, PROVIDER_PRESETS["ollama"])
    target_url = f"{base_url.rstrip('/')}/chat/completions"

    headers = {"Content-Type": "application/json"}
    if auth_header:
        headers["Authorization"] = auth_header
    elif personality.state.get("llm_api_key"):
        headers["Authorization"] = f"Bearer {personality.state['llm_api_key']}"

    def _forward():
        req = urllib.request.Request(
            target_url,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))

    try:
        response_data = await asyncio.to_thread(_forward)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Proxy upstream error: {exc}")

    usage = response_data.get("usage", {})
    in_tok = usage.get("prompt_tokens", 0)
    out_tok = usage.get("completion_tokens", 0)
    model_used = response_data.get("model") or body.get("model", "unknown")

    if in_tok or out_tok:
        result = personality.register_token_usage(
            provider=provider,
            model=model_used,
            input_tokens=in_tok,
            output_tokens=out_tok,
            cost_usd=None,
        )
        env_data = monitor.collect()
        update_payload = PetDisplayPayload(
            timestamp=datetime.now().isoformat(),
            emotion=result["emotion"] if result["speech"] else "focused",
            animation_id="pulse_finops",
            speech=result["speech"],
            sound_cue=result.get("sound_cue") or "none",
        )
        await manager.broadcast(enrich_stats(update_payload, env_data).model_dump_json())

    return JSONResponse(content=response_data)


@app.post("/v1/telemetry/tokens", dependencies=[Depends(verify_local_token)])
async def ingest_token_telemetry(event: TokenUsageEvent):
    result = personality.register_token_usage(
        provider=event.provider,
        model=event.model,
        input_tokens=event.input_tokens,
        output_tokens=event.output_tokens,
        cost_usd=event.cost_usd,
    )
    env_data = monitor.collect()
    current_emotion = result["emotion"] if result["speech"] else "idle"

    update_payload = PetDisplayPayload(
        timestamp=datetime.now().isoformat(),
        emotion=current_emotion,
        animation_id="pulse_finops",
        speech=result["speech"],
        sound_cue=result.get("sound_cue") or "none",
    )
    await manager.broadcast(enrich_stats(update_payload, env_data).model_dump_json())
    return {"status": "ok", **result}


@app.post("/v1/telemetry/config")
async def update_finops_config(event: FinOpsConfigEvent):
    updated = personality.update_finops_config(
        daily_budget_usd=event.daily_budget_usd,
        spike_threshold_usd=event.spike_threshold_usd,
        warning_percent=event.warning_percent,
    )
    env_data = monitor.collect()
    update_payload = PetDisplayPayload(
        timestamp=datetime.now().isoformat(),
        emotion="happy",
        animation_id="wave",
        speech=f"FinOps atualizado: teto ${updated['daily_budget_usd']:.2f} | pico ${updated['spike_threshold_usd']:.2f} ({updated['warning_percent']}%).",
        sound_cue="chirp",
    )
    await manager.broadcast(enrich_stats(update_payload, env_data).model_dump_json())
    return {"status": "ok", **updated}


@app.post("/v1/llm/config")
async def update_llm_config(event: LLMConfigEvent):
    updated = personality.update_llm_config(
        llm_provider=event.llm_provider,
        llm_model=event.llm_model,
        llm_base_url=event.llm_base_url,
        llm_api_key=event.llm_api_key,
    )
    env_data = monitor.collect()
    update_payload = PetDisplayPayload(
        timestamp=datetime.now().isoformat(),
        emotion="happy",
        animation_id="wave",
        speech=f"Cérebro alternado para {updated['llm_provider']} ({updated['llm_model']})!",
        sound_cue="chirp",
    )
    await manager.broadcast(enrich_stats(update_payload, env_data).model_dump_json())
    return {"status": "ok", **updated}


@app.websocket("/ws/pet")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        env_init = monitor.collect()
        initial = PetDisplayPayload(
            timestamp=datetime.now().isoformat(),
            emotion="happy",
            animation_id="wave",
            speech=f"Olá! {personality.state['name']} online ({personality.state.get('llm_provider', 'ollama')}).",
            sound_cue="chirp"
        )
        initial = enrich_stats(initial, env_init)
        await websocket.send_text(initial.model_dump_json())

        while True:
            raw_msg = await websocket.receive_text()
            event = json.loads(raw_msg)
            action = event.get("action")
            env_data = monitor.collect()

            if action == "pet_click":
                gained, msg = personality.register_interaction("pet_click")
                reaction = PetDisplayPayload(
                    timestamp=datetime.now().isoformat(),
                    emotion="happy" if gained else "curious",
                    animation_id="heart_jump",
                    speech=msg,
                    sound_cue="chirp"
                )
                await manager.broadcast(enrich_stats(reaction, env_data).model_dump_json())

            elif action == "feed_pet":
                gained, msg = personality.register_interaction("feed_pet")
                reaction = PetDisplayPayload(
                    timestamp=datetime.now().isoformat(),
                    emotion="happy",
                    animation_id="eat_snack",
                    speech=msg,
                    sound_cue="chirp"
                )
                await manager.broadcast(enrich_stats(reaction, env_data).model_dump_json())

            elif action == "update_finops":
                updated = personality.update_finops_config(
                    daily_budget_usd=event.get("daily_budget_usd"),
                    spike_threshold_usd=event.get("spike_threshold_usd"),
                    warning_percent=event.get("warning_percent"),
                )
                is_en = personality.state.get("language", "pt") == "en"
                msg = (
                    f"FinOps saved: cap ${updated['daily_budget_usd']:.2f} | spike ${updated['spike_threshold_usd']:.2f} ({updated['warning_percent']}%)."
                    if is_en
                    else f"FinOps salvo: teto ${updated['daily_budget_usd']:.2f} | pico ${updated['spike_threshold_usd']:.2f} ({updated['warning_percent']}%)."
                )
                reaction = PetDisplayPayload(
                    timestamp=datetime.now().isoformat(),
                    emotion="happy",
                    animation_id="wave",
                    speech=msg,
                    sound_cue="chirp"
                )
                await manager.broadcast(enrich_stats(reaction, env_data).model_dump_json())

            elif action == "update_llm":
                updated = personality.update_llm_config(
                    llm_provider=event.get("llm_provider"),
                    llm_model=event.get("llm_model"),
                    llm_base_url=event.get("llm_base_url"),
                    llm_api_key=event.get("llm_api_key"),
                )
                is_en = personality.state.get("language", "pt") == "en"
                prefix = "Brain" if is_en else "C\u00e9rebro"
                reaction = PetDisplayPayload(
                    timestamp=datetime.now().isoformat(),
                    emotion="happy",
                    animation_id="wave",
                    speech=f"{prefix}: {updated['llm_provider']} / {updated['llm_model']}",
                    sound_cue="chirp"
                )
                await manager.broadcast(enrich_stats(reaction, env_data).model_dump_json())

            elif action == "set_language":
                lang = personality.set_language(event.get("language", "pt"))
                reaction = PetDisplayPayload(
                    timestamp=datetime.now().isoformat(),
                    emotion="happy",
                    animation_id="wave",
                    speech="Language switched to English!" if lang == "en" else "Idioma alterado para Portugu\u00eas!",
                    sound_cue="chirp"
                )
                await manager.broadcast(enrich_stats(reaction, env_data).model_dump_json())

            elif action == "reset_finops":
                personality.reset_finops_today()
                is_en = personality.state.get("language", "pt") == "en"
                reaction = PetDisplayPayload(
                    timestamp=datetime.now().isoformat(),
                    emotion="happy",
                    animation_id="wave",
                    speech="FinOps counters reset for today ($0.00)!" if is_en else "Contadores FinOps zerados para hoje ($0.00)!",
                    sound_cue="chirp"
                )
                await manager.broadcast(enrich_stats(reaction, env_data).model_dump_json())

            elif action == "ask_summary":
                ctx = env_data.get("activity_context", "uso_geral")
                is_en = personality.state.get("language", "pt") == "en"
                prompt_ctx = (
                    f"Current context: {ctx}. User requested a quick FinOps and system status summary."
                    if is_en
                    else f"Contexto atual: {ctx}. O usu\u00e1rio pediu um resumo r\u00e1pido do status atual de FinOps e sistema."
                )
                sys_prompt = personality.get_system_prompt(prompt_ctx)
                query_text = (
                    "Give a quick FinOps and system status summary."
                    if is_en
                    else "Fa\u00e7a um resumo r\u00e1pido do status atual."
                )
                reply = await asyncio.to_thread(brain.reply_to_user, sys_prompt, query_text, env_data)
                await manager.broadcast(enrich_stats(reply, env_data).model_dump_json())

            elif action == "user_chat":
                user_text = event.get("text", "").strip()
                if user_text:
                    personality.register_interaction("user_chat")
                    ctx = env_data.get("activity_context", "uso_geral")
                    is_en = personality.state.get("language", "pt") == "en"
                    prompt_ctx = (
                        f"Current context: {ctx}. The user is chatting directly with you."
                        if is_en
                        else f"Contexto atual: {ctx}. O usu\u00e1rio est\u00e1 conversando diretamente com voc\u00ea."
                    )
                    sys_prompt = personality.get_system_prompt(prompt_ctx)
                    reply = await asyncio.to_thread(brain.reply_to_user, sys_prompt, user_text, env_data)
                    await manager.broadcast(enrich_stats(reply, env_data).model_dump_json())

    except WebSocketDisconnect:
        manager.disconnect(websocket)

