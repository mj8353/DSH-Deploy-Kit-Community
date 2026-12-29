"""Generate a private, static usage report on the host. No chat content or model calls."""
from datetime import datetime
from decimal import Decimal
from html import escape
import json
import go_routes

GO, API, GEMINI = "OpenCode Go", "OpenAI API", "Gemini API"
PREFIXES = {"go-": GO, "gpt-": API, "gemini-": GEMINI}
NAMES = {"go-" + key: name for key, name, *_ in go_routes.CATALOG}

# SpendLogs.startTime is a UTC timestamp without time zone in this deployment.
SQL = """
BEGIN READ ONLY;
SET LOCAL TIME ZONE 'UTC';
SET LOCAL statement_timeout = '10s';
WITH grouped AS (
 SELECT coalesce(nullif(model_group,''),'未标记') AS model,
        "startTime" >= now() - interval '24 hours' AS recent,
        count(*) FILTER (WHERE status='success') AS ok,
        count(*) FILTER (WHERE status IS DISTINCT FROM 'success') AS other,
        sum(CASE WHEN status='success' THEN prompt_tokens ELSE 0 END) AS input,
        sum(CASE WHEN status='success' THEN completion_tokens ELSE 0 END) AS output,
        sum(CASE WHEN status='success' THEN total_tokens ELSE 0 END) AS total,
        sum(spend) AS cost, min("startTime") AS first_at
 FROM "LiteLLM_SpendLogs" WHERE "startTime" <= now() GROUP BY 1,2
), cache_fields AS (
 SELECT model_group AS model, "startTime" AS started, prompt_tokens AS tokens,
        metadata #> '{usage_object,prompt_tokens_details}' AS details
 FROM "LiteLLM_SpendLogs"
 WHERE status='success' AND model_group ~ '^(gemini-|go-|gpt-)' AND "startTime" <= now()
), counters AS (
 SELECT model, started, tokens,
        CASE WHEN jsonb_typeof(details->'cached_tokens')='number'
             AND details->>'cached_tokens' ~ '^[0-9]{1,10}$'
             THEN (details->>'cached_tokens')::bigint END AS hits
 FROM cache_fields
), read_stats AS (
 SELECT model, started >= now()-interval '24 hours' AS recent,
        count(*) AS samples, sum(tokens) AS tokens, sum(hits) AS hits,
        count(*) FILTER (WHERE hits=0) AS misses
 FROM counters WHERE tokens>0 AND hits BETWEEN 0 AND tokens
 GROUP BY 1,2
)
SELECT json_build_object('end',extract(epoch from now()),'rows',json_agg(grouped),
 'reads',(SELECT json_agg(read_stats) FROM read_stats)) FROM grouped;
COMMIT;
"""


def gateway(s):
    raw=s.exec("db","psql","-XqAt","-U","litellm","-d","litellm","-v","ON_ERROR_STOP=1","-c",SQL)
    return json.loads(raw,parse_float=Decimal)


def channel(model):
    return next((v for k, v in PREFIXES.items() if model.startswith(k)), "其他")


def label(model):
    return NAMES.get(model, model)


def table(data, configured, recent):
    stats = {k: [0]*6 for k in configured}
    for r in data["rows"] or []:
        if recent and not r["recent"]:
            continue
        values = stats.setdefault(r["model"], [0]*6)
        for i, k in enumerate(("ok", "other", "input", "output", "total", "cost")):
            values[i] += r[k] or 0

    def row(title, numbers, group, summary=False):
        cost = numbers[-1]
        money = f"${cost:,.6f}" if cost > 0 else "—"
        if group == GO:
            money = "订阅"
        cells = "".join(f"<td>{n:,}</td>" for n in numbers[:-1])
        return f'<tr class="{"group" if summary else "model"}"><th>{escape(title)}</th>{cells}<td>{money}</td></tr>'

    main, idle = [], []
    for group in [*PREFIXES.values(), "其他"]:
        keys = sorted((k for k in stats if channel(k) == group), key=lambda k: -stats[k][4])
        if not keys:
            continue
        totals = [sum(col) for col in zip(*(stats[k] for k in keys))]
        main.append(row(group, totals, group, True))
        for k in keys:
            name = label(k) + ("" if k in configured else "（历史）")
            if sum(stats[k][:2]):
                main.append(row(name, stats[k], group))
            else:
                idle.append(escape(group + " · " + name))
    result = ('<div class="scroll"><table><thead><tr><th>渠道 / 模型</th><th>成功</th><th>未成功</th>'
              '<th>输入</th><th>输出</th><th>总 token</th><th>网关估价</th></tr></thead><tbody>'
              + "".join(main) + "</tbody></table></div>")
    if idle:
        result += f'<details><summary>无调用的 {len(idle)} 个模型</summary>' + "<br>".join(idle) + "</details>"
    return result


def provider_reads(data, recent):
    # Go can report reads without writes. Do not treat missing reads as misses.
    groups = {g: {} for g in PREFIXES.values()}
    for source, keys in (("rows", ("ok",)), ("reads", ("samples", "misses", "tokens", "hits"))):
        for r in data.get(source) or []:
            model = r["model"]
            group = channel(model)
            if group not in groups or (recent and not r["recent"]):
                continue
            stats = groups[group].setdefault(model, dict.fromkeys(("ok", "samples", "misses", "tokens", "hits"), 0))
            for k in keys:
                stats[k] += r[k]

    def row(title, ok, samples, misses, tokens, hits, style="model"):
        coverage = f"{samples:,} / {ok:,}" if ok else "无成功调用"
        detail = '<td colspan="4">未采集</td>' if ok else '<td colspan="4">—</td>'
        if tokens:
            detail = (f'<td>{misses:,}</td><td>{tokens:,}</td><td>{hits:,}</td>'
                      f'<td><strong>{hits/tokens:.2%}</strong></td>')
        return f'<tr class="{style}"><th>{escape(title)}</th><td>{coverage}</td>{detail}</tr>'

    rows = []
    for group, models in groups.items():
        total = {k: sum(s[k] for s in models.values()) for k in ("ok", "samples", "misses", "tokens", "hits")}
        rows.append(row(group, **total, style="group"))
        for model in sorted(models, key=lambda m: -models[m]["tokens"]):
            if models[model]["ok"]:
                rows.append(row(label(model), **models[model]))
    page = ('<h3>缓存读取</h3><div class="scroll"><table><thead><tr>'
            '<th>渠道 / 模型</th><th>已采集 / 成功</th><th>零命中次数</th><th>已采集输入</th>'
            '<th>缓存读取</th><th>命中率</th></tr></thead><tbody>' + "".join(rows)
            + '</tbody></table></div><p>命中率按输入 token 加权。零命中次数仅统计明确上报读取为 0 的请求。'
              '含首次请求和短测试，缺失明细不计入比例。各渠道的额度抵扣规则不同。</p>')
    return page


def report(s):
    data=gateway(s)
    stamp=datetime.fromtimestamp(float(data['end'])).astimezone().strftime('%Y-%m-%d %H:%M %Z')
    mode="模拟流量 · 金额与缓存均为测试数据" if s.lab else "网关估算 · 额度和账单以供应商为准"
    page="""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>模型用量 | DSH Community</title>
<style>body{font:16px/1.6 system-ui;color:#17263a;background:#f7f9fc;margin:3vw auto;max-width:1100px;padding:1rem}
h1,h2{letter-spacing:.03em}h2{border-top:2px solid #144578;padding-top:1rem;margin-top:3rem}
.scroll{overflow:auto}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;background:white}
td,th{padding:.5rem;text-align:right;white-space:nowrap;border-bottom:1px solid #dfe6ee}th:first-child{text-align:left}
.group{background:#deefee;color:#145045;font-weight:600}small,p,details{color:#485872}</style>"""
    page+=f'<h1>模型用量</h1><p>DSH Community · {mode}</p><small>{escape(stamp)} · 仅统计本实例数据库仍保留的调用</small>'
    for recent,title in [(True,"最近 24 小时"),(False,"全部记录")]:
        page+=f"<h2>{title}</h2>"+table(data,s.models,recent)+provider_reads(data,recent)
    return page+'</html>'
