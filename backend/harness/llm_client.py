import os
import random
import re
import threading
import time

from dotenv import load_dotenv
from openai import OpenAI, RateLimitError, BadRequestError

load_dotenv()

PROVIDERS = {
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "key_env": "GROQ_API_KEY",
        "model_env": "GROQ_MODEL",
    },
    "gemini": {
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "key_env": "GEMINI_API_KEY",
        "model_env": "GEMINI_MODEL",
    },
}

# At most N model calls in flight at once across all agents in this process.
_LLM_SLOTS = threading.BoundedSemaphore(int(os.getenv("MAX_INFLIGHT_LLM_CALLS", "2")))


class LLMClient:
    def __init__(self, provider: str | None = None):
        provider = provider or os.getenv("LLM_PROVIDER", "groq")
        cfg = PROVIDERS[provider]
        api_key = os.getenv(cfg["key_env"])
        if not api_key:
            raise RuntimeError(f"Set {cfg['key_env']} in your .env first")
        # max_retries=0: our own loop below handles every retry, outside the slot.
        self.client = OpenAI(api_key=api_key, base_url=cfg["base_url"], max_retries=0)
        self.model = os.getenv(cfg["model_env"])

    def chat(self, messages: list[dict], tools: list[dict] | None = None):
        """One LLM call. Throttled globally, waits out rate limits, retries malformed output."""
        kwargs = {"model": self.model, "messages": messages}
        if tools:
            kwargs["tools"] = tools
        for attempt in range(12):
            try:
                with _LLM_SLOTS:
                    resp = self.client.chat.completions.create(**kwargs)
                return resp.choices[0].message
            except RateLimitError as e:
                m = re.search(r"try again in ([\d.]+)s", str(e))
                wait = (float(m.group(1)) if m else 5) + 1 + random.random() * 3  # jitter
                time.sleep(min(wait, 45))  # sleep outside the slot so other calls can go
            except BadRequestError as e:
                # The model produced a malformed tool call; sampling is random, so retry.
                if "Parsing failed" in str(e) and attempt < 3:
                    continue
                raise
        raise RuntimeError("Rate limit: gave up after 12 retries")