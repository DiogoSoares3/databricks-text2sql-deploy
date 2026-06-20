import type { ReactNode } from 'react'

interface Props {
  children: ReactNode
}

export default function Layout({ children }: Props) {
  const layoutClassName = 'app-shell'
  const mainClassName = 'app-main'

  return (
    <div className={layoutClassName}>
      <main className={mainClassName}>{children}</main>
    </div>
  )
}
