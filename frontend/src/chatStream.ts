export type Source = { url?: string; title: string; kind?: 'document'; page?: number | null; document_id?: string }
export type Conversation = { id: string; title: string; created_at: string; updated_at: string }
export type ChatResult = {
  response: string; speech_text: string; sources: Source[]; response_time: number;
  conversation?: Conversation; ttft?: number;
}

type StreamCallbacks = {
  delta: (text: string) => void;
  reset: () => void;
  tool: (name: string) => void;
  working: () => void;
}

// Parse newline-delimited JSON independently of HTTP chunk boundaries, including
// UTF-8 characters split across byte chunks. Only a valid terminal done commits UI.
export async function readChatStream(response: Response, callbacks: StreamCallbacks): Promise<ChatResult> {
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new Error(typeof body?.detail === 'string' ? body.detail : 'Request failed.')
  }
  if (!response.headers.get('content-type')?.includes('application/x-ndjson') || !response.body) {
    throw new Error('Invalid stream response.')
  }
  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8', { fatal: true })
  let buffer = ''
  let assembled = ''
  const MAX_LINE = 2_000_000
  function parse(line: string): ChatResult | undefined {
    if (!line.trim()) return
    if (line.length > MAX_LINE) throw new Error('Stream event too large.')
    const event = JSON.parse(line)
    if (!event || typeof event !== 'object') throw new Error('Invalid stream event.')
    switch (event.type) {
      case 'delta':
        if (typeof event.text !== 'string') throw new Error('Invalid text fragment.')
        assembled += event.text
        if (assembled.length > 200_000) throw new Error('Response too large.')
        callbacks.delta(event.text)
        return
      case 'reset': assembled = ''; callbacks.reset(); return
      case 'tool':
        if (typeof event.name !== 'string') throw new Error('Invalid tool event.')
        callbacks.tool(event.name); return
      case 'working': callbacks.working(); return
      case 'heartbeat': return
      case 'error': throw new Error(typeof event.message === 'string' ? event.message : 'Stream failed.')
      case 'done':
        if (event.status !== 'success' || typeof event.response !== 'string' || event.response !== assembled ||
            typeof event.speech_text !== 'string' || !Array.isArray(event.sources) ||
            !Number.isFinite(event.response_time) || !Number.isFinite(event.ttft) ||
            event.ttft < 0 || event.response_time < event.ttft) throw new Error('Invalid final response.')
        return event as ChatResult
      default: throw new Error('Unknown stream event.')
    }
  }
  try {
    while (true) {
      const { done, value } = await reader.read()
      buffer += done ? decoder.decode() : decoder.decode(value, { stream: true })
      let newline: number
      while ((newline = buffer.indexOf('\n')) !== -1) {
        const line = buffer.slice(0, newline)
        buffer = buffer.slice(newline + 1)
        const result = parse(line)
        if (result) return result
      }
      if (buffer.length > MAX_LINE) throw new Error('Stream event too large.')
      if (done) throw new Error('Connection ended before a complete response.')
    }
  } finally {
    // A completed stream has already saved its final exchange. Cancel unread
    // bytes on protocol errors or UI abort, without masking the original error.
    void reader.cancel().catch(() => undefined)
    reader.releaseLock()
  }
}
