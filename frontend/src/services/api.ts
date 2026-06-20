import type { ChatResponse, ChatTurn } from '../types'

const BASE_URL = '/api'

export async function sendChatMessage(
  question: string,
  history: ChatTurn[],
): Promise<ChatResponse> {
  const res = await fetch(`${BASE_URL}/chat/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question, history }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail ?? 'Request failed')
  }
  return res.json() as Promise<ChatResponse>
}
