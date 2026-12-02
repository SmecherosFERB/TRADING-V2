import clsx from 'clsx'
import type { ButtonHTMLAttributes, HTMLAttributes, ReactNode } from 'react'

export function Card({ className, ...p }: HTMLAttributes<HTMLDivElement>) {
  return <div className={clsx('rounded-xl border border-zinc-800 bg-zinc-900/60 shadow-sm', className)} {...p} />
}

export function CardHeader({ title, right, sub }: { title: ReactNode; right?: ReactNode; sub?: ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-3 border-b border-zinc-800/80 px-4 py-3">
      <div>
        <h3 className="text-sm font-semibold text-zinc-100">{title}</h3>
        {sub && <p className="mt-0.5 text-xs text-zinc-500">{sub}</p>}
      </div>
      {right}
    </div>
  )
}

type Tone = 'neutral' | 'green' | 'amber' | 'red' | 'blue'
const tones: Record<Tone, string> = {
  neutral: 'bg-zinc-800 text-zinc-300 ring-zinc-700',
  green: 'bg-emerald-500/10 text-emerald-300 ring-emerald-500/30',
  amber: 'bg-amber-500/10 text-amber-300 ring-amber-500/30',
  red: 'bg-rose-500/10 text-rose-300 ring-rose-500/30',
  blue: 'bg-sky-500/10 text-sky-300 ring-sky-500/30',
}

export function Badge({ tone = 'neutral', className, children }: { tone?: Tone; className?: string; children: ReactNode }) {
  return (
    <span className={clsx('inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-xs font-medium ring-1 ring-inset', tones[tone], className)}>
      {children}
    </span>
  )
}

export function Button({ variant = 'primary', className, ...p }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'ghost' }) {
  return (
    <button
      className={clsx(
        'inline-flex items-center justify-center gap-2 rounded-lg px-3 py-1.5 text-sm font-medium transition disabled:cursor-not-allowed disabled:opacity-50',
        variant === 'primary' ? 'bg-emerald-500 text-zinc-950 hover:bg-emerald-400' : 'text-zinc-300 hover:bg-zinc-800',
        className,
      )}
      {...p}
    />
  )
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={clsx('animate-pulse rounded-md bg-zinc-800/70', className)} />
}

export function Segmented<T extends string>({ value, options, onChange }: {
  value: T
  options: { value: T; label: string }[]
  onChange: (v: T) => void
}) {
  return (
    <div className="inline-flex rounded-lg bg-zinc-900 p-0.5 ring-1 ring-zinc-800">
      {options.map((o) => (
        <button
          key={o.value}
          onClick={() => onChange(o.value)}
          className={clsx('rounded-md px-3 py-1 text-xs font-medium transition',
            value === o.value ? 'bg-zinc-700 text-white' : 'text-zinc-400 hover:text-zinc-200')}
        >
          {o.label}
        </button>
      ))}
    </div>
  )
}

export function Stat({ label, value, tone, hint }: { label: string; value: ReactNode; tone?: 'green' | 'red'; hint?: ReactNode }) {
  return (
    <div>
      <div className="text-xs text-zinc-500">{label}</div>
      <div className={clsx('num mt-0.5 text-lg font-semibold',
        tone === 'green' ? 'text-emerald-400' : tone === 'red' ? 'text-rose-400' : 'text-zinc-100')}>
        {value}
      </div>
      {hint && <div className="text-xs text-zinc-500">{hint}</div>}
    </div>
  )
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-1 px-6 py-12 text-center">
      <div className="text-sm font-medium text-zinc-300">{title}</div>
      {children && <div className="max-w-md text-xs text-zinc-500">{children}</div>}
    </div>
  )
}
