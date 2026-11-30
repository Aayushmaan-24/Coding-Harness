import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

PROVIDERS = {
    "groq" : {
        "base_url" : "https://api.groq.com/openai/v1",
        "key_env" : "GROQ_API_KEY",
        "model_env" : "GROQ_MODEL",
    },
    "gemini" : {
        "base_url" : "https://generativelanguage.googleapis.com/v1beta/openai/",
        "key_env" : "GEMINI_API_KEY",
        "model_env" : "GEMINI_MODEL",
    },
}

class LLMClient:
    def __init__(self, provider: str | None = None):
        provider = provider or os.get_env("LLM_PROVIDER", "groq")
        cfg = PROVIDERS[provider]
        api_key = os.get_env(cfg['key_env'])
        if not api_key:
            raise RuntimeError(f"Set {cfg['key_env']} in your .env first")
        self.client = OpenAI(api_key = api_key, base_url=cfg['base_url'])
        self.model = os.get_env(cfg['model_env'])

    def chat(self, messages: list[dict], tools: list[dict] | None = None):
        """One LLM call. Returns the assistant message (text and/or tool_calls)."""
        kwargs = {
            "model" : self.model,
            "messages" : messages
        }
        if tools:
            kwargs['tools'] = tools
        response = self.client.chat.completions.create(**kwargs)
        return response.choices[0].message