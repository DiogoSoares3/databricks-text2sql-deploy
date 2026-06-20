export type MessageRole = 'user' | 'assistant'

export interface Message {
  id: string
  role: MessageRole
  content: string
  timestamp: string
  status?: 'sent' | 'seen'
  chart?: string | null
  sql?: string | null
}

export interface ConversationSummary {
  id: string
  title: string
  preview: string
  lastUpdated: string
  accent: string
  messages: Message[]
}

export interface SuggestionCard {
  id: string
  label: string
  prompt: string
}

export interface ChatTurn {
  role: MessageRole
  content: string
}

export interface ChatResponse {
  answer: string
  chart: string | null
  sql: string | null
}
