import type React from 'react'
import type { ReactNode } from 'react'
import { money } from '../format'

export function Card({
  title,
  children,
  className = '',
  actions,
  ...rest
}: {
  title?: ReactNode
  children: ReactNode
  className?: string
  actions?: ReactNode
} & React.HTMLAttributes<HTMLElement>) {
  return (
    <section
      className={`rounded-xl border border-zinc-800/80 bg-zinc-900/60 p-4 ${className}`}
      {...rest}
    >
      {(title || actions) && (
        <div className="mb-3 flex items-center justify-between gap-2">
          {title && (
            <h2 className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
              {title}
            </h2>
          )}
          {actions}
        </div>
      )}
      {children}
    </section>
  )
}

export function Money({ cents, className = '' }: { cents: number; className?: string }) {
  const color = cents < 0 ? 'text-zinc-100' : 'text-emerald-400'
  return (
    <span className={`tabular-nums ${color} ${className}`}>
      {cents > 0 ? '+' : ''}
      {money(cents)}
    </span>
  )
}

export function CategoryBadge({
  category,
  onClick,
  title,
}: {
  category: { name: string; icon: string | null; color: string | null } | null
  onClick?: () => void
  title?: string
}) {
  const isNone = !category || category.name === 'Sin categoría'
  return (
    <button
      type="button"
      onClick={onClick}
      title={title}
      disabled={!onClick}
      className={`inline-flex max-w-full items-center gap-1 rounded-full border px-2 py-0.5 text-xs whitespace-nowrap ${
        isNone
          ? 'border-amber-500/40 bg-amber-500/10 text-amber-300'
          : 'border-zinc-700/80 bg-zinc-800/60 text-zinc-200'
      } ${onClick ? 'cursor-pointer hover:border-zinc-500' : ''}`}
      style={!isNone && category?.color ? { color: category.color } : undefined}
    >
      <span aria-hidden>{category?.icon ?? '❔'}</span>
      <span className="truncate">{category?.name ?? 'Sin categoría'}</span>
    </button>
  )
}

export function SourceBadge({ source }: { source: 'pdf' | 'email' }) {
  return (
    <span
      className={`rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${
        source === 'pdf'
          ? 'bg-sky-500/15 text-sky-300'
          : 'bg-violet-500/15 text-violet-300'
      }`}
    >
      {source}
    </span>
  )
}

export function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-1 py-8 text-center text-sm text-zinc-500">
      {children}
    </div>
  )
}

export function ErrorNote({ message }: { message: string | null }) {
  if (!message) return null
  return (
    <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm text-red-300">
      {message}
    </div>
  )
}
