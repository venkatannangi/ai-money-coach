"""Project settings. Import this module before google.adk or litellm."""

import os
from pathlib import Path

import certifi
from dotenv import dotenv_values

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# This Mac's Python has no certificate bundle of its own, so use certifi's.
os.environ.setdefault("SSL_CERT_FILE", certifi.where())
# Use LiteLLM's bundled model list instead of downloading it at start-up.
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")

# Groq's free limits apply to each model separately, so agents are spread out.
# gpt-oss-20b often sends broken tool calls (hour 2 check), so it only writes text.
MODELS = {
    "coach": "groq/openai/gpt-oss-20b",
    "categoriser": "groq/openai/gpt-oss-120b",
    "waste_finder": "groq/qwen/qwen3.8-27b",
    "planner": "groq/openai/gpt-oss-120b",
    "helper": "groq/qwen/qwen3.8-27b",
}


# Groq also limits how much Qwen may write each minute. It allows 1,000; keep a little spare.
OUTPUT_TOKENS_PER_MINUTE = {"groq/qwen/qwen3.8-27b": 950}


class MissingKeyError(RuntimeError):
    pass


def groq_api_key(env_file: Path = PROJECT_ROOT / ".env") -> str:
    key = (os.environ.get("GROQ_API_KEY") or dotenv_values(env_file).get("GROQ_API_KEY") or "").strip()
    if not key:
        raise MissingKeyError("GROQ_API_KEY is empty. Add your key to the .env file in the project folder.")
    return key
