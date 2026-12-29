// Cordis transport extension. Only this local provider needs LiteLLM session affinity.
export const name = 'dsh-go-session'
export function apply(ctx) {
  ctx.on('llm-pi-ai/request-headers', (request, headers, next) => {
    if (request.provider === 'litellm-go' && request.baseURL.replace(/\/$/, '') === 'http://litellm:4000/v1') {
      const id = request.sessionId
      if (!id || !/^[a-zA-Z0-9_-]{8,}$/.test(id)) {
        throw new Error('OpenCode Go 需要有效的 DSH 会话，请在对话中调用。')
      }
      headers.set('x-litellm-session-id', id)
    }
    return next()
  })
}
