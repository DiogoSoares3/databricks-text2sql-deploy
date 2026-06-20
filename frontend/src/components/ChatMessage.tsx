import { useState } from 'react'
import type { Message } from '../types'
import Visible from './Visible'

interface Props {
  message: Message
}

export default function ChatMessage({ message }: Props) {
  const [chartFailed, setChartFailed] = useState(false)
  const isAssistant = message.role === 'assistant'
  const articleClassName = isAssistant
    ? 'chat-message chat-message-assistant'
    : 'chat-message chat-message-user'
  const badgeLabel = isAssistant ? 'IA' : 'Você'
  const localizedStatus = message.status === 'seen' ? 'visto' : 'enviado'
  const footerLabel = isAssistant
    ? message.timestamp
    : `${message.timestamp}${message.status ? ` · ${localizedStatus}` : ''}`

  return (
    <article className={articleClassName}>
      <div className="chat-message-meta">
        <span className="chat-message-badge">{badgeLabel}</span>
        <span className="chat-message-time">{footerLabel}</span>
      </div>
      <p className="chat-message-content">{message.content}</p>
      <Visible when={Boolean(message.chart)}>
        {chartFailed ? (
          <p className="chat-message-chart-error">Não foi possível carregar o gráfico.</p>
        ) : (
          <img
            className="chat-message-chart"
            src={message.chart ?? undefined}
            alt="Gráfico gerado para a resposta"
            onError={() => setChartFailed(true)}
          />
        )}
      </Visible>
      <Visible when={Boolean(message.sql?.trim())}>
        <div className="chat-message-sql">
          <span className="chat-message-sql-title">SQL</span>
          <pre className="chat-message-sql-code">
            <code>{message.sql}</code>
          </pre>
        </div>
      </Visible>
    </article>
  )
}
