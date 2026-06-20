import { useEffect, useRef, useState } from 'react'
import ChatHistory from '../components/ChatHistory'
import ChatInput from '../components/ChatInput'
import ErrorToast from '../components/ErrorToast'
import TypingIndicator from '../components/TypingIndicator'
import Visible from '../components/Visible'
import { sendChatMessage } from '../services/api'
import type { ChatTurn, ConversationSummary, Message, SuggestionCard } from '../types'

type ThemeMode = 'system' | 'light' | 'dark'
type ResolvedTheme = 'light' | 'dark'

const THEME_STORAGE_KEY = 'chat-theme-mode'
const CONVERSATIONS_STORAGE_KEY = 'chat-conversations'
const ACTIVE_CONVERSATION_STORAGE_KEY = 'chat-active-conversation-id'

const suggestionCards: SuggestionCard[] = [
  {
    id: 'schema',
    label: 'Entender',
    prompt: 'O que existe hoje na base?',
  },
  {
    id: 'pipeline',
    label: 'Investigar',
    prompt: 'Onde estão os principais gargalos?',
  },
  {
    id: 'brief',
    label: 'Resumo',
    prompt: 'Me dê um resumo rápido do projeto.',
  },
]

const initialConversations: ConversationSummary[] = [
  {
    id: 'conv-platform',
    title: 'Visão da plataforma',
    preview: 'Uma leitura simples da arquitetura.',
    lastUpdated: 'Agora mesmo',
    accent: 'azure',
    messages: [
      {
        id: 'msg-1',
        role: 'assistant',
        content:
          'Se quiser explicar a plataforma, eu começaria pelo fluxo: entrada dos dados, tratamento e consulta.',
        timestamp: '09:12',
      },
      {
        id: 'msg-2',
        role: 'user',
        content: 'Quero uma versão mais clara disso para a tela inicial.',
        timestamp: '09:14',
        status: 'seen',
      },
      {
        id: 'msg-3',
        role: 'assistant',
        content:
          'Vale dividir em três partes: origem dos dados, organização da base e acesso por conversa.',
        timestamp: '09:15',
      },
    ],
  },
  {
    id: 'conv-queries',
    title: 'Tom da conversa',
    preview: 'Como deixar a experiência mais natural.',
    lastUpdated: 'Ontem',
    accent: 'sky',
    messages: [
      {
        id: 'msg-4',
        role: 'assistant',
        content:
          'A interface precisa sair da frente. O foco tem que ser a pergunta e a resposta.',
        timestamp: '18:22',
      },
      {
        id: 'msg-5',
        role: 'user',
        content: 'O que faz isso parecer mais próximo de um chat bom de usar?',
        timestamp: '18:23',
        status: 'seen',
      },
      {
        id: 'msg-6',
        role: 'assistant',
        content:
          'Texto curto, bom espaçamento e sugestões que pareçam úteis de verdade.',
        timestamp: '18:24',
      },
    ],
  },
  {
    id: 'conv-launch',
    title: 'Antes de publicar',
    preview: 'Os últimos ajustes da experiência.',
    lastUpdated: 'Quinta-feira',
    accent: 'cobalt',
    messages: [
      {
        id: 'msg-7',
        role: 'assistant',
        content:
          'Antes de publicar, eu revisaria responsividade, contraste e a clareza do estado vazio.',
        timestamp: '15:40',
      },
    ],
  },
]

function createEmptyConversation(): ConversationSummary {
  const conversationId = `conv-${Date.now()}`

  return {
    id: conversationId,
    title: 'Nova conversa',
    preview: 'Faça uma pergunta para começar.',
    lastUpdated: 'Agora',
    accent: 'azure',
    messages: [],
  }
}

function resolveStoredTheme(): ThemeMode {
  if (typeof window === 'undefined') {
    return 'system'
  }

  const storedTheme = window.localStorage.getItem(THEME_STORAGE_KEY)

  if (storedTheme === 'light' || storedTheme === 'dark' || storedTheme === 'system') {
    return storedTheme
  }

  return 'system'
}

function isMessage(value: unknown): value is Message {
  if (!value || typeof value !== 'object') {
    return false
  }

  const candidate = value as Partial<Message>

  return (
    typeof candidate.id === 'string' &&
    (candidate.role === 'user' || candidate.role === 'assistant') &&
    typeof candidate.content === 'string' &&
    typeof candidate.timestamp === 'string'
  )
}

function isConversationSummary(value: unknown): value is ConversationSummary {
  if (!value || typeof value !== 'object') {
    return false
  }

  const candidate = value as Partial<ConversationSummary>

  return (
    typeof candidate.id === 'string' &&
    typeof candidate.title === 'string' &&
    typeof candidate.preview === 'string' &&
    typeof candidate.lastUpdated === 'string' &&
    typeof candidate.accent === 'string' &&
    Array.isArray(candidate.messages) &&
    candidate.messages.every(isMessage)
  )
}

function resolveStoredConversations(): ConversationSummary[] {
  if (typeof window === 'undefined') {
    return initialConversations
  }

  const storedValue = window.localStorage.getItem(CONVERSATIONS_STORAGE_KEY)

  if (!storedValue) {
    return initialConversations
  }

  try {
    const parsedValue = JSON.parse(storedValue) as unknown

    if (Array.isArray(parsedValue) && parsedValue.every(isConversationSummary)) {
      return parsedValue.length > 0 ? parsedValue : [createEmptyConversation()]
    }
  } catch {
    return initialConversations
  }

  return initialConversations
}

function resolveStoredActiveConversationId(conversations: ConversationSummary[]): string {
  if (typeof window === 'undefined') {
    return conversations[0]?.id ?? ''
  }

  const storedValue = window.localStorage.getItem(ACTIVE_CONVERSATION_STORAGE_KEY)

  if (storedValue && conversations.some((conversation) => conversation.id === storedValue)) {
    return storedValue
  }

  return conversations[0]?.id ?? ''
}

function resolveSystemTheme(): ResolvedTheme {
  if (typeof window === 'undefined') {
    return 'light'
  }

  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

export default function ChatPage() {
  const [themeMode, setThemeMode] = useState<ThemeMode>(resolveStoredTheme)
  const [systemTheme, setSystemTheme] = useState<ResolvedTheme>(resolveSystemTheme)
  const [conversations, setConversations] = useState<ConversationSummary[]>(resolveStoredConversations)
  const [activeConversationId, setActiveConversationId] = useState(() =>
    resolveStoredActiveConversationId(resolveStoredConversations()),
  )
  const [draft, setDraft] = useState('')
  const [isMobileSidebarOpen, setIsMobileSidebarOpen] = useState(false)
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const chatHistoryRef = useRef<HTMLDivElement>(null)

  function toggleMobileSidebar() {
    setIsMobileSidebarOpen((prev) => !prev)
  }

  function closeMobileSidebar() {
    setIsMobileSidebarOpen(false)
  }

  useEffect(() => {
    const mediaQuery = window.matchMedia('(prefers-color-scheme: dark)')

    function handleSystemThemeChange(event: MediaQueryListEvent) {
      setSystemTheme(event.matches ? 'dark' : 'light')
    }

    setSystemTheme(mediaQuery.matches ? 'dark' : 'light')
    mediaQuery.addEventListener('change', handleSystemThemeChange)

    return () => {
      mediaQuery.removeEventListener('change', handleSystemThemeChange)
    }
  }, [])

  useEffect(() => {
    window.localStorage.setItem(THEME_STORAGE_KEY, themeMode)
  }, [themeMode])

  useEffect(() => {
    window.localStorage.setItem(CONVERSATIONS_STORAGE_KEY, JSON.stringify(conversations))
  }, [conversations])

  useEffect(() => {
    window.localStorage.setItem(ACTIVE_CONVERSATION_STORAGE_KEY, activeConversationId)
  }, [activeConversationId])

  useEffect(() => {
    const hasActiveConversation = conversations.some(
      (conversation) => conversation.id === activeConversationId,
    )

    if (!hasActiveConversation && conversations[0]) {
      setActiveConversationId(conversations[0].id)
    }
  }, [activeConversationId, conversations])

  const resolvedTheme = themeMode === 'system' ? systemTheme : themeMode

  useEffect(() => {
    document.documentElement.dataset.theme = resolvedTheme
  }, [resolvedTheme])

  const activeConversation =
    conversations.find((conversation) => conversation.id === activeConversationId) ??
    conversations[0] ??
    createEmptyConversation()
  const isEmptyConversation = activeConversation.messages.length === 0
  const themeButtonLabel =
    themeMode === 'system'
      ? `Tema: sistema (${resolvedTheme === 'light' ? 'claro' : 'escuro'})`
      : `Tema: ${themeMode === 'light' ? 'claro' : 'escuro'}`
  const themeDescription =
    themeMode === 'system'
      ? 'Seguindo a aparência do sistema operacional'
      : `Definido manualmente para o modo ${resolvedTheme === 'light' ? 'claro' : 'escuro'}`
  const sidebarItems = conversations.map((conversation) => {
    const isActive = conversation.id === activeConversation.id
    const buttonClassName = isActive
      ? 'sidebar-thread-button sidebar-thread-button-active'
      : 'sidebar-thread-button'

    return (
      <div
        key={conversation.id}
        className={isActive ? 'sidebar-thread-item sidebar-thread-item-active' : 'sidebar-thread-item'}
      >
        <button
          className={buttonClassName}
          type="button"
          onClick={() => { setActiveConversationId(conversation.id); closeMobileSidebar(); }}
        >
          <span className={`sidebar-thread-accent sidebar-thread-accent-${conversation.accent}`} />
          <span className="sidebar-thread-copy">
            <span className="sidebar-thread-title-row">
              <span className="sidebar-thread-title">{conversation.title}</span>
              <span className="sidebar-thread-time">{conversation.lastUpdated}</span>
            </span>
            <span className="sidebar-thread-preview">{conversation.preview}</span>
          </span>
        </button>
        <button
          className="sidebar-thread-delete-button"
          type="button"
          aria-label={`Excluir conversa ${conversation.title}`}
          onClick={() => handleDeleteConversation(conversation.id)}
        >
          <svg
            aria-hidden="true"
            className="sidebar-thread-delete-icon"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M3 6h18" />
            <path d="M8 6V4.8c0-.44.36-.8.8-.8h6.4c.44 0 .8.36.8.8V6" />
            <path d="M6.8 6l.72 11.04c.05.75.67 1.33 1.42 1.33h6.12c.75 0 1.37-.58 1.42-1.33L17.2 6" />
            <path d="M10 10.2v4.8" />
            <path d="M14 10.2v4.8" />
          </svg>
        </button>
      </div>
    )
  })
  const suggestionItems = suggestionCards.map((card) => (
    <button
      key={card.id}
      className="suggestion-card"
      type="button"
      onClick={() => setDraft(card.prompt)}
    >
      <span className="suggestion-card-label">{card.label}</span>
      <span className="suggestion-card-prompt">{card.prompt}</span>
    </button>
  ))
  const topbarTitle = activeConversation.title
  const topbarSubtitle = `${activeConversation.messages.length} mensagens`
  const greetingEyebrow = 'Oráculo'
  const greetingTitle = 'Pergunte.'
  const greetingBody = 'Respostas curtas, claras e com contexto.'
  const composerValue = draft
  const currentYear = new Date().getFullYear()
  const emptyStateSection = (
    <section className="chat-empty-state">
      <span className="chat-empty-eyebrow">{greetingEyebrow}</span>
      <h2 className="chat-empty-title">{greetingTitle}</h2>
      <p className="chat-empty-body">{greetingBody}</p>
      <div className="suggestion-grid">{suggestionItems}</div>
    </section>
  )
  const historySection = (
    <div ref={chatHistoryRef} className="chat-history-wrapper">
      <ChatHistory messages={activeConversation.messages} />
      {isLoading && (
        <div className="typing-indicator-wrapper">
          <TypingIndicator />
        </div>
      )}
    </div>
  )

  function handleThemeToggle() {
    const nextTheme: ThemeMode =
      themeMode === 'system' ? 'dark' : themeMode === 'dark' ? 'light' : 'system'
    setThemeMode(nextTheme)
  }

  function handleNewConversation() {
    const nextConversation = createEmptyConversation()

    setConversations((currentConversations) => [nextConversation, ...currentConversations])
    setActiveConversationId(nextConversation.id)
    setDraft('')
  }

  function handleDeleteConversation(conversationId: string) {
    const filteredConversations = conversations.filter(
      (conversation) => conversation.id !== conversationId,
    )
    const nextConversations =
      filteredConversations.length > 0 ? filteredConversations : [createEmptyConversation()]
    const nextActiveConversationId = nextConversations.some(
      (conversation) => conversation.id === activeConversationId,
    )
      ? activeConversationId
      : nextConversations[0].id

    setConversations(nextConversations)
    setActiveConversationId(nextActiveConversationId)
    setDraft('')
  }

  function updatePendingMessage(
    conversationId: string,
    messageId: string,
    content: string,
    chart: string | null = null,
    sql: string | null = null,
  ) {
    setConversations((currentConversations) =>
      currentConversations.map((conversation) => {
        if (conversation.id !== conversationId) {
          return conversation
        }

        return {
          ...conversation,
          messages: conversation.messages.map((message) =>
            message.id === messageId ? { ...message, content, chart, sql } : message,
          ),
        }
      }),
    )
  }

  async function handleSendMessage(text: string) {
    if (isLoading) return

    const timestamp = new Date().toLocaleTimeString('pt-BR', {
      hour: '2-digit',
      minute: '2-digit',
    })
    const targetConversationId = activeConversation.id
    const history: ChatTurn[] = activeConversation.messages.map((message) => ({
      role: message.role,
      content: message.content,
    }))
    const nextUserMessage: Message = {
      id: `user-${Date.now()}`,
      role: 'user',
      content: text,
      timestamp,
      status: 'seen',
    }
    setIsLoading(true)
    setError(null)
    const pendingMessageId = `assistant-${Date.now() + 1}`
    const pendingAssistantMessage: Message = {
      id: pendingMessageId,
      role: 'assistant',
      content: 'Pensando…',
      timestamp,
    }

    setConversations((currentConversations) =>
      currentConversations.map((conversation) => {
        if (conversation.id !== targetConversationId) {
          return conversation
        }

        const nextTitle =
          conversation.title === 'Nova conversa' ? text.slice(0, 36) : conversation.title

        return {
          ...conversation,
          title: nextTitle,
          preview: text,
          lastUpdated: 'Agora',
          messages: [...conversation.messages, nextUserMessage, pendingAssistantMessage],
        }
      }),
    )
    setDraft('')

    try {
      const response = await sendChatMessage(text, history)
      updatePendingMessage(
        targetConversationId,
        pendingMessageId,
        response.answer,
        response.chart,
        response.sql,
      )
    } catch (error) {
      const detail = error instanceof Error ? error.message : 'erro desconhecido'
      updatePendingMessage(
        targetConversationId,
        pendingMessageId,
        `Não consegui responder agora (${detail}).`,
      )
    } finally {
      setIsLoading(false)
    }
  }

  const shellClassName = isMobileSidebarOpen ? 'chat-screen chat-sidebar-open' : 'chat-screen'
  const heroClassName = isEmptyConversation ? 'chat-panel-body chat-panel-body-empty' : 'chat-panel-body'
  const footerLabel = `Plataforma de Dados UFSC · ${currentYear}`
  const topbarLabel = 'Conversa'
  const brandTitle = 'Oráculo Grupo 1'
  const brandSubtitle = 'Respostas sobre a plataforma'
  const newConversationLabel = 'Nova conversa'
  const recentChatsLabel = 'Recentes'

  return (
    <div className={shellClassName}>
      <aside className="chat-sidebar">
        <div className="brand-block">
          <span className="brand-mark">G1</span>
          <div className="brand-copy">
            <span className="brand-title">{brandTitle}</span>
            <span className="brand-subtitle">{brandSubtitle}</span>
          </div>
        </div>

        <button
          className="sidebar-primary-button"
          type="button"
          onClick={handleNewConversation}
        >
          {newConversationLabel}
        </button>

        <div className="sidebar-section">
          <div className="sidebar-section-header">
            <span className="sidebar-section-title">{recentChatsLabel}</span>
            <span className="sidebar-section-meta">{conversations.length}</span>
          </div>
          <div className="sidebar-thread-list">{sidebarItems}</div>
        </div>

        <div className="sidebar-footer">
          <button className="theme-toggle-button" type="button" onClick={handleThemeToggle}>
            {themeButtonLabel}
          </button>
          <p className="theme-toggle-copy">{themeDescription}</p>
          <span className="sidebar-footnote">{footerLabel}</span>
        </div>
      </aside>

      <Visible when={isMobileSidebarOpen}>
        <div className="sidebar-backdrop" role="presentation" onClick={closeMobileSidebar} />
      </Visible>

      <section className="chat-panel">
        <header className="chat-topbar">
          <button
            className="sidebar-menu-button"
            type="button"
            aria-label="Open sidebar"
            onClick={toggleMobileSidebar}
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <line x1="3" y1="6" x2="21" y2="6" />
              <line x1="3" y1="12" x2="21" y2="12" />
              <line x1="3" y1="18" x2="21" y2="18" />
            </svg>
          </button>
          <div className="chat-topbar-copy">
            <span className="chat-topbar-label">{topbarLabel}</span>
            <h1 className="chat-topbar-title">{topbarTitle}</h1>
            <p className="chat-topbar-subtitle">{topbarSubtitle}</p>
          </div>
        </header>

        <div className={heroClassName}>
          <Visible when={isEmptyConversation}>{emptyStateSection}</Visible>
          <Visible when={!isEmptyConversation}>{historySection}</Visible>
        </div>

        <div className="chat-panel-footer">
          <ChatInput value={composerValue} onChange={setDraft} onSubmit={handleSendMessage} disabled={isLoading} />
        </div>
      </section>
      {error && (
        <ErrorToast
          message={error}
          onDismiss={() => setError(null)}
          onRetry={() => {
            setError(null)
            const lastUserMessage = activeConversation.messages.filter(m => m.role === 'user').pop()
            if (lastUserMessage) {
              handleSendMessage(lastUserMessage.content)
            }
          }}
        />
      )}
    </div>
  )
}
