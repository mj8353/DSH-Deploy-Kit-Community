// Run from the installed DSH llm-pi-ai package, with only a dummy credential.
import { Context } from '@deepseek-ai/cordis'
import LlmRuntime, { BlockAssembler } from '@deepseek-ai/dsh-llm'
import * as PiAi from './lib/index.js'
import assert from 'node:assert/strict'
import { randomUUID } from 'node:crypto'
const { provider, plugin } = JSON.parse(process.argv[2])
const Session = await import('data:text/javascript;base64,' + Buffer.from(plugin).toString('base64'))
const ctx = new Context()
process.env.LITELLM_OPENAI_API_KEY = 'test-fixture'
let count = 0, expected
globalThis.fetch = async (url, opts) => {
  const request = new Request(url, opts)
  assert.equal(request.url, 'http://litellm:4000/v1/chat/completions')
  assert.equal(request.headers.get('authorization'), 'Bearer test-fixture')
  assert.equal(request.headers.get('x-litellm-session-id'), expected)
  const data = await request.json()
  assert.equal(data.stream, true)
  assert.equal(data.store, undefined)
  if (data.model === 'go-deepseek-v4.1-flash') assert.equal(data.reasoning_effort, 'high')
  count++
  return new Response('data: {"choices":[{"index":0,"delta":{"role":"assistant","content":"OK"},"finish_reason":null}]}\n\ndata: {"choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n', {headers:{'Content-Type':'text/event-stream'}})
}
try {
  await ctx.plugin(LlmRuntime)
  await ctx.plugin(Session)
  await ctx.plugin(PiAi, {providers:{'litellm-go': provider}})
  expected = randomUUID()
  for (const [i,m] of [...provider.models,provider.models[0]].entries()) {
    if (i===2) expected = randomUUID()
    const out = new BlockAssembler()
    const options = {provider:'litellm-go',model:m.id, messages:[],sessionId:expected,
      reasoningEffort:m.reasoningEfforts.high || Object.keys(m.reasoningEfforts)[0]}
    for await (const chunk of ctx.llm.stream(options)) out.push(chunk)
    assert.equal(out.finish.kind,'stop')
  }
  assert.equal(count,provider.models.length+1)
  console.log('DSH mock streams, session propagation and model profiles OK:',count)
} finally { await ctx.fiber.dispose() }
