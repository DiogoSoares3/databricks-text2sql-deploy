import type { ChangeEvent, FormEvent, KeyboardEvent } from 'react'
import { useEffect, useRef } from 'react'

interface Props {
  value: string
  onChange: (text: string) => void
  onSubmit: (text: string) => void
  disabled?: boolean
}

export default function ChatInput({ value, onChange, onSubmit, disabled = false }: Props) {
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto'
      textareaRef.current.style.height = `${textareaRef.current.scrollHeight}px`
    }
  }, [value])

  function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()

    if (!value.trim() || disabled) {
      return
    }

    onSubmit(value.trim())
  }

  function handleChange(e: ChangeEvent<HTMLTextAreaElement>) {
    onChange(e.target.value)
  }

  function handleKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === 'Enter') {
      if (e.ctrlKey || e.shiftKey) {
        return
      }
      e.preventDefault()
      if (!disabled && value.trim()) {
        onSubmit(value.trim())
      }
    }
  }

  const isSubmitDisabled = !value.trim() || disabled
  const composerActions = [
    { icon: '⌘', label: 'Sugestões' },
    { icon: '+', label: 'Contexto' },
  ]
  const actionButtons = composerActions.map((action) => (
    <button key={action.label} type="button" className="composer-action-button" disabled={disabled}>
      <span aria-hidden="true">{action.icon}</span>
      <span>{action.label}</span>
    </button>
  ))
  const submitButtonClassName = isSubmitDisabled
    ? 'composer-submit-button composer-submit-button-disabled'
    : 'composer-submit-button'

  return (
    <form className="chat-composer" onSubmit={handleSubmit}>
      <label className="sr-only" htmlFor="chat-message">
        Mensagem
      </label>
      <textarea
        ref={textareaRef}
        id="chat-message"
        className="chat-composer-input"
        value={value}
        onChange={handleChange}
        onKeyDown={handleKeyDown}
        placeholder="Pergunte o que você quiser... (Enter para enviar, Ctrl+Enter para nova linha)"
        rows={1}
        disabled={disabled}
      />
      <div className="chat-composer-footer">
        <div className="chat-composer-actions">{actionButtons}</div>
        <button className={submitButtonClassName} type="submit" disabled={isSubmitDisabled}>
          {disabled ? 'Enviando...' : 'Perguntar'}
        </button>
      </div>
    </form>
  )
}
