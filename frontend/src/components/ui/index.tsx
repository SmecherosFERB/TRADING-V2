import clsx from 'clsx'
import type { ButtonHTMLAttributes, ComponentType, HTMLAttributes, ReactNode } from 'react'

export function Card({ className, ...p }: HTMLAttributes<HTMLDivElement>) {
  return <div className={clsx('rounded-2xl border border-zinc-800/80 bg-gradient-to-b from-zinc-900/90 to-zinc-900/50 shadow-sm shadow-black/30 ring-1 ring-inset ring-white/[0.03]', className)} {...p} />
}

export function CardHeader({ title, right, sub }: { title: ReactNode; right?: ReactNode; sub?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3 border-b border-zinc-800/80 px-4 py-3">
      <div>
        <h3 className="text-sm font-semibold text-zinc-100">{title}</h3>
        {sub && <p className="mt-0.5 text-xs text-zinc-400">{sub}</p>}
      </div>
      {right}
    </div>
  )
}

type Tone = 'neutral' | 'green' | 'amber' | 'red' | 'blue' | 'violet'
const tones: Record<Tone, string> = {
  neutral: 'bg-zinc-800 text-zinc-300 ring-zinc-700',
  green: 'bg-emerald-500/10 text-emerald-300 ring-emerald-500/30',
  amber: 'bg-amber-500/10 text-amber-300 ring-amber-500/30',
  red: 'bg-rose-500/10 text-rose-300 ring-rose-500/30',
  blue: 'bg-sky-500/10 text-sky-300 ring-sky-500/30',
  violet: 'bg-violet-500/15 text-violet-200 ring-violet-500/30',
}

export function Badge({ tone = 'neutral', className, children }: { tone?: Tone; className?: string; children: ReactNode }) {
  return (
    <span className={clsx('inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-xs font-medium ring-1 ring-inset', tones[tone], className)}>
      {children}
    </span>
  )
}

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger'
type Size = 'sm' | 'md'
const VARIANT: Record<Variant, string> = {
  primary: 'bg-emerald-500 text-zinc-950 hover:bg-emerald-400 shadow-[0_0_0_1px_rgba(16,185,129,.35),0_6px_16px_-6px_rgba(16,185,129,.55)]',
  secondary: 'border border-zinc-700 bg-zinc-900/60 text-zinc-200 hover:border-zinc-600 hover:bg-zinc-800',
  ghost: 'text-zinc-300 hover:bg-zinc-800/80 hover:text-zinc-100',
  danger: 'text-rose-300 hover:bg-rose-500/10 hover:text-rose-200',
}
const SIZE: Record<Size, string> = { sm: 'h-8 px-3 text-xs', md: 'h-9 px-3.5 text-sm' }
export const focusRing = 'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400/60 focus-visible:ring-offset-2 focus-visible:ring-offset-zinc-950'

/** Button look for elements that are not <button>s (download links). */
export function buttonClass(variant: Variant = 'primary', size: Size = 'md', className?: string) {
  return clsx('inline-flex min-h-10 select-none items-center justify-center gap-2 rounded-lg font-medium transition sm:min-h-0',
    'disabled:cursor-not-allowed disabled:opacity-50', focusRing, VARIANT[variant], SIZE[size], className)
}

export function Button({ variant = 'primary', size = 'md', className, type = 'button', ...p }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: Size }) {
  return <button type={type} className={buttonClass(variant, size, className)} {...p} />
}

export function IconButton({ label, icon: Icon, variant = 'ghost', size = 'sm', className, ...p }:
  Omit<ButtonHTMLAttributes<HTMLButtonElement>, 'children'> & { label: string; icon: ComponentType<{ className?: string }>; variant?: Variant; size?: Size }) {
  return (
    <Button aria-label={label} title={label} variant={variant} size={size}
      className={clsx('min-w-10 px-0 sm:min-w-0', size === 'sm' ? 'w-8' : 'w-9', className)} {...p}>
      <Icon className="size-4" />
    </Button>
  )
}

const DOT = { green: 'bg-emerald-400', amber: 'bg-amber-400', red: 'bg-rose-400', violet: 'bg-violet-400' }

export function ToggleChip({ pressed, onClick, dot, count, children }:
  { pressed: boolean; onClick: () => void; dot?: keyof typeof DOT; count?: number; children: ReactNode }) {
  return (
    <button type="button" aria-pressed={pressed} onClick={onClick}
      className={clsx('inline-flex h-8 min-h-10 items-center gap-1.5 whitespace-nowrap rounded-full px-3 text-xs font-medium ring-1 ring-inset transition sm:min-h-0', focusRing,
        pressed ? 'bg-zinc-800 text-zinc-100 ring-zinc-600' : 'text-zinc-400 ring-zinc-800 hover:text-zinc-200 hover:ring-zinc-700')}>
      {dot && <span className={clsx('size-1.5 rounded-full', DOT[dot], !pressed && 'opacity-50')} />}
      {children}
      {count != null && <span className={clsx('num rounded-full px-1.5 text-[10px]', pressed ? 'bg-zinc-700 text-zinc-200' : 'bg-zinc-900 text-zinc-500')}>{count}</span>}
    </button>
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
    <div role="group" className="inline-flex rounded-lg bg-zinc-900 p-0.5 ring-1 ring-zinc-800">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          aria-pressed={value === o.value}
          onClick={() => onChange(o.value)}
          className={clsx('h-7 min-h-9 whitespace-nowrap rounded-md px-3 text-xs font-medium transition sm:min-h-0', focusRing,
            value === o.value ? 'bg-zinc-700 text-white shadow-sm' : 'text-zinc-400 hover:text-zinc-200')}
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
      <div className="text-xs text-zinc-400">{label}</div>
      <div className={clsx('num mt-0.5 text-lg font-semibold',
        tone === 'green' ? 'text-emerald-400' : tone === 'red' ? 'text-rose-400' : 'text-zinc-100')}>
        {value}
      </div>
      {hint && <div className="text-xs text-zinc-400">{hint}</div>}
    </div>
  )
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-1 px-6 py-12 text-center">
      <div className="text-sm font-medium text-zinc-300">{title}</div>
      {children && <div className="max-w-md text-xs text-zinc-400">{children}</div>}
    </div>
  )
}
