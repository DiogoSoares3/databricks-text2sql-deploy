import { useEffect, useRef } from 'react'
import type { Message } from '../types'
import ChatMessage from './ChatMessage'

interface Props {
  messages: Message[]
}

export default function ChatHistory({ messages }: Props) {
  const containerRef = useRef<HTMLElement>(null)

  useEffect(() => {
    if (containerRef.current) {
      containerRef.current.scrollTop = containerRef.current.scrollHeight
    }
  }, [messages])

  const messageItems = messages.map((message) => (
    <ChatMessage key={message.id} message={message} />
  ))

  return (
    <section ref={containerRef} className="chat-history" aria-label="Conversation messages">
      {messageItems}
    </section>
  )
}
