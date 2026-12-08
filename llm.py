"""One small client for free AI services that speak the OpenAI chat format."""
import json
import os
import re
import time
from pathlib import Path

import requests

# name: (address, default model, environment variable holding the key)
PROVIDERS = {
    "groq":   ("https://api.groq.com/openai/v1/chat/completions", "openai/gpt-oss-120b", "GROQ_API_KEY"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "gemini-3.8-flash", "GEMINI_API_KEY"),
    "ollama": ("http://127.0.0.1:11434/v1/chat/completions", "qwen2.5:3b", None),
}


class LLMError(Exception):
    pass


def load_env(path=Path(__file__).parent / ".env"):
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            key, sep, value = line.partition("=")
            if sep and not key.strip().startswith("#") and value.strip():
                os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def provider():
    """The chosen provider, or None to use the offline planner."""
    name = os.environ.get("LLM_PROVIDER", "").strip().lower()
    if name:
        return name if name in PROVIDERS else None
    return next((n for n, (_, _, key) in PROVIDERS.items() if key and os.environ.get(key)), None)


def chat(system, user, want_json=True, retries=2):
    name = provider()
    if not name:
        raise LLMError("No AI provider configured.")
    url, model, key = PROVIDERS[name]
    headers = {"User-Agent": "ce-dss/2.0"}
    if key:
        if not os.environ.get(key):
            raise LLMError(f"{key} is missing.")
        headers["Authorization"] = "Bearer " + os.environ[key]
    body = {"model": os.environ.get("LLM_MODEL") or model, "temperature": 0,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if want_json:
        body["response_format"] = {"type": "json_object"}
    for attempt in range(retries + 1):
        try:
            reply = requests.post(url, headers=headers, json=body, timeout=90)
        except requests.RequestException as error:
            raise LLMError(f"Could not reach {name} ({type(error).__name__}).")
        if reply.status_code == 429 and attempt < retries:     # free-tier rate limit
            try:
                wait = float(reply.headers.get("retry-after", 20))
            except ValueError:
                wait = 20
            time.sleep(min(wait, 60))
            continue
        if reply.status_code != 200:
            raise LLMError(f"{name} returned error {reply.status_code}: {reply.text[:200]}")
        try:
            text = reply.json()["choices"][0]["message"]["content"]
            if not want_json:
                return text.strip()
            return json.loads(re.search(r"\{.*\}", text, re.S).group(0))
        except (KeyError, IndexError, TypeError, ValueError, AttributeError):
            raise LLMError(f"{name} sent a reply that could not be read.")
