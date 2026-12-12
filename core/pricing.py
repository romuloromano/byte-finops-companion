import json
from pathlib import Path

DEFAULT_PRICING_PER_1M = {
    # OpenAI
    "gpt-4o": {"input": 2.50, "output": 10.00},
    "gpt-4o-mini": {"input": 0.15, "output": 0.60},
    "o3-mini": {"input": 1.10, "output": 4.40},
    # Anthropic
    "claude-3-7-sonnet": {"input": 3.00, "output": 15.00},
    "claude-3-5-haiku": {"input": 0.80, "output": 4.00},
    # Google Gemini
    "gemini-2.5-pro": {"input": 1.25, "output": 10.00},
    "gemini-2.5-flash": {"input": 0.15, "output": 0.60},
    # DeepSeek / Groq
    "deepseek-chat": {"input": 0.27, "output": 1.10},
    "deepseek-reasoner": {"input": 0.55, "output": 2.19},
}


class PricingCatalog:
    def __init__(self, pricing_file: str = "pricing.json"):
        self.path = Path(pricing_file)
        if not self.path.exists():
            self.path.write_text(
                json.dumps(DEFAULT_PRICING_PER_1M, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )

    def estimate_cost_usd(
        self, provider: str, model: str, input_tokens: int, output_tokens: int
    ) -> float:
        prov = (provider or "").lower().strip()
        if prov in ("ollama", "local", "lmstudio", "llamacpp"):
            return 0.0

        catalog = DEFAULT_PRICING_PER_1M
        if self.path.exists():
            try:
                catalog = json.loads(self.path.read_text(encoding="utf-8"))
            except Exception:
                catalog = DEFAULT_PRICING_PER_1M

        model_key = (model or "").lower().strip()
        rates = None
        for key, val in catalog.items():
            if key.lower() in model_key:
                rates = val
                break

        if not rates:
            return 0.0

        cost = (input_tokens / 1_000_000.0) * rates["input"] + (
            output_tokens / 1_000_000.0
        ) * rates["output"]
        return round(cost, 6)
