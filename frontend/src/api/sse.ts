type Handler = (data: any) => void

export async function streamChat(
  payload: { content: string; conversation_id: number | null },
  handlers: Record<string, Handler>,
  signal?: AbortSignal,
): Promise<void> {
  const base = import.meta.env.VITE_API_BASE || '/api'
  const token = localStorage.getItem('zhixu_token') || ''

  const response = await fetch(`${base}/chat/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
    signal,
  })

  if (!response.ok) {
    let detail = ''
    try {
      const data = await response.json()
      detail = typeof data?.detail === 'string' ? data.detail : ''
    } catch {
      /* ignore */
    }
    if (response.status === 401) {
      localStorage.removeItem('zhixu_token')
      window.location.href = '/login'
    }
    throw new Error(detail || `请求失败（${response.status}）`)
  }
  if (!response.body) {
    throw new Error('当前浏览器不支持流式响应')
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })

    const chunks = buffer.split('\n\n')
    buffer = chunks.pop() || ''

    for (const chunk of chunks) {
      const trimmed = chunk.trim()
      if (!trimmed || trimmed.startsWith(':')) continue

      let event = 'message'
      const dataLines: string[] = []
      for (const line of chunk.split('\n')) {
        if (line.startsWith('event:')) event = line.slice(6).trim()
        else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim())
      }
      if (!dataLines.length) continue

      try {
        handlers[event]?.(JSON.parse(dataLines.join('\n')))
      } catch (error) {
        console.warn('[sse] 无法解析事件', event, error)
      }
    }
  }
}
