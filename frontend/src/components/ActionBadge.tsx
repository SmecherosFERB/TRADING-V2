import clsx from 'clsx'
import type { ActionKind, Signal } from '../lib/types'
import { fmtPrice, fmtQty } from '../lib/format'

const STYLE: Record<ActionKind, { label: string; cls: string }> = {
  buy: { label: 'BUY', cls: 'bg-emerald-500 text-zinc-950 ring-emerald-400' },
  buy_half: { label: 'BUY ½', cls: 'bg-emerald-500/15 text-emerald-300 ring-emerald-500/50' },
  short: { label: 'SHORT', cls: 'bg-violet-500 text-white ring-violet-400' },
  short_half: { label: 'SHORT ½', cls: 'bg-violet-500/15 text-violet-200 ring-violet-500/50' },
  wait: { label: 'WAIT', cls: 'bg-amber-500/10 text-amber-300 ring-amber-500/30' },
  skip: { label: 'SKIP', cls: 'bg-rose-500/10 text-rose-300 ring-rose-500/30' },
  expired: { label: 'EXPIRED', cls: 'bg-zinc-800 text-zinc-400 ring-zinc-700' },
}
const DERIVED: Record<string, ActionKind> = { confirmed: 'buy', watch: 'wait', no_buy: 'skip' }

export const actionOf = (s: Signal): ActionKind => s.action_now?.action ?? s.action ?? DERIVED[s.status] ?? 'skip'

export function orderLine(s: Signal): string {
  const qty = s.action_now?.qty ?? s.qty
  const short = s.direction === 'short'
  const how = s.entry_type === 'buy_stop'
    ? `${short ? 'Sell short stop' : 'Buy stop'} ${fmtPrice(s.entry)}`
    : short ? 'Sell short at next open' : 'Buy at next open'
  const unit = s.market === 'stocks' ? (qty === 1 ? 'share' : 'shares') : 'units'
  return `${how} · stop ${fmtPrice(s.stop)} · target ${fmtPrice(s.target_2r)} · ${fmtQty(qty, s.market)} ${unit}`
}

/** The app puts no money on this signal's strategy: it is shown and tracked, never an order. */
export const hasNoMoney = (s: Signal): boolean => s.action_now?.watch_only === true
export const isWatchOnly = (s: Signal): boolean => hasNoMoney(s) && actionOf(s) === 'wait'

export function ActionBadge({ action, watchOnly, className }: { action: ActionKind; watchOnly?: boolean; className?: string }) {
  const st = watchOnly ? { label: 'WATCH', cls: 'bg-zinc-800/70 text-zinc-300 ring-zinc-700' } : STYLE[action]
  return (
    <span className={clsx('inline-flex items-center rounded-md px-2 py-0.5 text-xs font-bold tracking-wide ring-1 ring-inset', st.cls, className)}>
      {st.label}
    </span>
  )
}

/** True for actions that are an order to place now (BUY, BUY ½, SHORT, SHORT ½). */
export const isOrder = (a: ActionKind) => a === 'buy' || a === 'buy_half' || a === 'short' || a === 'short_half'
