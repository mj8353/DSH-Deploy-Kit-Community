"""Go-only chat aliases. Independent API key and namespace."""
import json
from pathlib import Path

PROVIDER = "litellm-go"
BASE = "http://litellm:4000/v1"
KEY = "LITELLM_OPENAI_API_KEY"
SECRET = "DSH_OPENCODE_GO_KEY"
GO = "https://opencode.ai/inference/go/openai/v1"
CATALOG = json.loads(Path(__file__).with_name("go_models.json").read_text())


def gateway_route(mid):
    # Go translates text models to Chat Completions, including Messages-native models.
    return {"model_name": "go-" + mid, "litellm_params": {
        "model": "openai/" + mid, "api_base": GO, "api_key": "os.environ/" + SECRET,
        "extra_headers": {"User-Agent": "DeepSeek-Harness/DSH-Kit (LiteLLM; OpenCode Go)"},
        "num_retries": 0,
    }, "model_info": {"mode": "chat", "supports_function_calling": True,
                      "supports_reasoning": True, "input_cost_per_token": 0.0,
                      "output_cost_per_token": 0.0, "cache_read_input_token_cost": 0.0}}


def provider(catalog):
    models = []
    for mid, label, context, output, vision, efforts in catalog:
        item = {"id": "go-" + mid, "name": label + " · Go", "contextWindow": context,
                "maxTokens": output, "input": ["text", "image"] if vision else ["text"],
                "reasoningEfforts": {e: e for e in efforts} or False}
        if mid.startswith("deepseek-"):
            item["compat"] = {"requiresReasoningContentOnAssistantMessages": True}
        models.append(item)
    return {"displayName": "OpenCode Go · LiteLLM", "apiKeyEnv": KEY,
            "api": "openai-completions", "baseURL": BASE,
            "retryPolicy": {"mode": "normal", "maxRetries": 0},
            "compat": {"supportsStore": False, "supportsDeveloperRole": False,
                       "supportsStrictMode": False, "maxTokensField": "max_tokens",
                       "supportsReasoningEffort": True, "thinkingFormat": "openai"},
            "models": models}
