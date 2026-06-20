import { useEffect } from 'react'

interface Props {
  message: string
  onDismiss: () => void
  onRetry?: () => void
  duration?: number
}

export default function ErrorToast({ message, onDismiss, onRetry, duration = 4000 }: Props) {
  useEffect(() => {
    const timer = setTimeout(() => {
      onDismiss()
    }, duration)

    return () => clearTimeout(timer)
  }, [duration, onDismiss])

  return (
    <div className="error-toast" role="alert">
      <div className="error-toast-content">
        <svg className="error-toast-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <circle cx="12" cy="12" r="10" />
          <line x1="12" y1="8" x2="12" y2="12" />
          <line x1="12" y1="16" x2="12.01" y2="16" />
        </svg>
        <span className="error-toast-message">{message}</span>
      </div>
      <div className="error-toast-actions">
        {onRetry && (
          <button className="error-toast-retry" type="button" onClick={onRetry}>
            Tentar novamente
          </button>
        )}
        <button className="error-toast-dismiss" type="button" onClick={onDismiss} aria-label="Fechar notificação">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <line x1="18" y1="6" x2="6" y2="18" />
            <line x1="6" y1="6" x2="18" y2="18" />
          </svg>
        </button>
      </div>
    </div>
  )
}
