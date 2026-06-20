import type { ReactNode } from 'react'

interface VisibleProps {
  when: boolean
  children: ReactNode
}

export default function Visible({ when, children }: VisibleProps) {
  if (!when) {
    return null
  }

  return <>{children}</>
}
