"""One catalogue for the gateway, Cell profile and Virtual Key allowlist."""
import go_routes as go
OPENAI_MODELS = ("gpt-6.2-sol", "gpt-6.3-astra")

KEYS = dict(openai="DSH_OPENAI_API_KEY", gemini="DSH_GEMINI_API_KEY",
            go=go.SECRET)
REF = "LITELLM_OPENAI_API_KEY"
COMMON = dict(baseURL="http://litellm:4000/v1", apiKeyEnv=REF)


def catalogue(modules, lab):
    rows, providers = [], {}
    for name in modules:
        if name in ("openai", "gemini"):
            chat = name == "gemini"
            ids = ["gemini-helium"] if chat else list(OPENAI_MODELS)
            url = "https://generativelanguage.googleapis.com/v1beta/openai/" if chat else "https://api.openai.com/v1"
            for mid in ids:
                rows.append(dict(model_name=mid, litellm_params=dict(
                    model="openai/"+mid, api_base=url, api_key="os.environ/"+KEYS[name]),
                    model_info={"mode": "chat" if chat else "responses"}))
            models = [dict(id=mid) for mid in ids]
            if chat:
                models[0]["compat"] = dict(supportsStore=False)
            else:
                models[0]["input"] = ["text", "image"]
            providers["litellm-"+name] = dict(COMMON, api="openai-completions" if chat else "openai-responses", models=models)
        if name == "go":
            rows.extend(go.gateway_route(m[0]) for m in go.CATALOG)
            providers[go.PROVIDER] = go.provider(go.CATALOG)
    if lab:
        for row in rows:
            p = row["litellm_params"]
            if p["api_base"].startswith("https://"):
                p["api_base"] = "http://fixture:8800/v1"
    first = next(iter(providers))
    default = {"provider":first, "model":providers[first]["models"][0]["id"]}
    patch = [{"id":"agent-default-model", "config":default},
             {"id":"llm-pi-ai","config":{"providers":providers}},
             {"id":"plugin-market","config":{"indexes":["git+https://github.com/masszhou/dsh-plugin-index.git"]}}]
    if "go" in modules:
        patch.append({"insert":[{"id":"dsh-go-session","name":"./go-session.mjs"}]})
    return dict(model_list=rows, general_settings=dict(master_key="os.environ/LITELLM_MASTER_KEY",
                database_url="os.environ/DATABASE_URL"), litellm_settings=dict(
                turn_off_message_logging=True, redact_user_api_key_info=True, redact_messages_in_exceptions=True,
                default_key_generate_params={"allowed_routes":["llm_api_routes"]})), patch
