import clsx from 'clsx'
import { Link } from 'react-router'
import type { Signal } from '../lib/types'
import { fmtMoney, fmtPrice, fmtQty, todayLocal } from '../lib/format'
import { ActionBadge, actionOf, isOrder, isWatchOnly } from './ActionBadge'
import { BuyForm } from './BuyForm'

const EXIT_TEXT: Record<string, string> = {
  fixed: 'Exit at the stop, at the 2R target or after 20 days.',
  partial_trail: 'Sell half at the 2R target and move the stop to entry; sell the rest on a close through EMA20 (max 40 days).',
  trail_ema20: 'Exit at the stop or on a close through EMA20 (max 40 days).',
  chandelier: 'Exit on a trailing stop 3 ATR from the best price (max 40 days).',
}

const pct = (x: number, from: number) => {
  const v = ((x - from) / from) * 100
  return `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v).toFixed(1)}%`
}

type Rung = { key: string; label: string; price: number; dot: string; text: string; note?: string }

/** Entry, stop and targets as one price ladder (highest price on top), the size to trade today, and what to do. */
export function PlanBlock({ s }: { s: Signal }) {
  const short = s.direction === 'short'
  const action = actionOf(s)
  const order = isOrder(action)
  const perUnit = Math.abs(s.entry - s.stop)
  const qty = order && s.action_now ? s.action_now.qty : (s.plan_now?.qty ?? s.qty)
  const risk = order && s.action_now ? s.action_now.risk_amount : (s.plan_now?.risk_amount ?? s.risk_amount)
  const capital = s.plan_now?.capital ?? s.sizing?.capital
  const unit = s.market === 'stocks' ? 'shares' : 'units'
  const how = s.entry_type === 'next_open' ? (short ? 'Short at the open' : 'At the open') : `${short ? 'Sell stop' : 'Buy stop'} at ${fmtPrice(s.entry)}`
  const rungs: Rung[] = [
    { key: 't3', label: 'Target 3R', price: s.target_3r, dot: 'bg-emerald-400/60', text: 'text-emerald-300', note: pct(s.target_3r, s.entry) },
    { key: 't2', label: 'Target 2R', price: s.target_2r, dot: 'bg-emerald-400', text: 'text-emerald-400', note: pct(s.target_2r, s.entry) },
    { key: 'entry', label: short ? 'Short entry' : 'Entry', price: s.entry, dot: 'bg-zinc-200', text: 'text-zinc-50',
      note: s.entry_type === 'next_open' ? 'next open, estimated' : short ? 'fills if price falls to it' : 'fills if price rises to it' },
    { key: 'stop', label: 'Stop', price: s.stop, dot: 'bg-rose-400', text: 'text-rose-400', note: `${pct(s.stop, s.entry)}, risk ${fmtPrice(perUnit)} / unit` },
  ]
  rungs.sort((a, b) => b.price - a.price)
  const reasons = s.action_now?.reasons ?? []
  const why = order ? reasons : reasons.slice(1)
  return (
    <section aria-labelledby="plan-title" className="surface overflow-hidden">
      <div className="flex items-center justify-between gap-3 border-b border-zinc-800/80 px-5 py-3.5">
        <div className="flex items-center gap-2.5">
          <ActionBadge action={action} watchOnly={isWatchOnly(s)} className="text-sm" />
          <h2 id="plan-title" className="text-sm font-semibold text-zinc-100">Trade plan</h2>
        </div>
        <span className="rounded-md bg-zinc-800/70 px-2 py-0.5 text-xs text-zinc-300">{how}</span>
      </div>

      <div className="px-5 pt-4">
        <p className="text-base leading-snug text-zinc-50">
          {order
            ? <>{short ? 'Short' : 'Buy'} <span className="num font-semibold">{fmtQty(qty, s.market)}</span> {unit}{s.entry_type === 'next_open' ? ' at the next open' : <> with a {short ? 'sell' : 'buy'} stop at <span className="num font-semibold">{fmtPrice(s.entry)}</span></>}.</>
            : (reasons[0] ?? s.reasons[0] ?? 'No order today.')}
        </p>
        {why.length > 0 && (
          <ul className="mt-2 space-y-1 text-xs text-amber-300">{why.map((r) => <li key={r}>{r}</li>)}</ul>
        )}
        {short && <p className="mt-2 text-xs text-violet-300">Short signal: start on paper; borrow costs and squeeze risk.</p>}
      </div>

      <ol aria-label="Price levels" className={clsx('relative mx-5 mt-4 space-y-0.5', !order && 'opacity-80')}>
        {/* the rail: green above the entry, red below (for shorts the other way round) */}
        <span aria-hidden className={clsx('absolute bottom-3 left-[5px] top-3 w-0.5 rounded-full bg-gradient-to-b',
          short ? 'from-rose-400/50 via-zinc-600/60 to-emerald-400/50' : 'from-emerald-400/50 via-zinc-600/60 to-rose-400/50')} />
        {rungs.map((r) => (
          <li key={r.key} className="relative flex items-baseline gap-3 py-1.5 pl-6">
            <span aria-hidden className={clsx('absolute left-0 top-1/2 size-3 -translate-y-1/2 rounded-full ring-4 ring-zinc-900', r.dot)} />
            <span className="w-24 shrink-0 text-xs text-zinc-400">{r.label}</span>
            <span className={clsx('num text-lg font-semibold', r.text)}>{fmtPrice(r.price)}</span>
            <span className="num ml-auto truncate text-right text-xs text-zinc-500">{r.note}</span>
          </li>
        ))}
      </ol>

      <dl className="mx-5 mt-4 grid grid-cols-3 divide-x divide-zinc-800/80 rounded-lg border border-zinc-800/80 bg-zinc-950/40">
        <div className="px-3 py-2.5"><dt className="text-xs text-zinc-400">Quantity</dt><dd className="num mt-0.5 font-semibold text-zinc-100">{fmtQty(qty, s.market)}</dd></div>
        <div className="px-3 py-2.5"><dt className="text-xs text-zinc-400">Risk</dt>
          <dd className="num mt-0.5 font-semibold text-zinc-100">{fmtMoney(risk)}{capital ? <span className="ml-1 text-xs font-normal text-zinc-500">{((risk / capital) * 100).toFixed(2)}%</span> : null}</dd></div>
        <div className="px-3 py-2.5"><dt className="text-xs text-zinc-400">Position value</dt><dd className="num mt-0.5 font-semibold text-zinc-100">{fmtMoney(qty * s.entry)}</dd></div>
      </dl>

      <div className="space-y-1 px-5 pt-3 text-xs text-zinc-500">
        <p>{EXIT_TEXT[s.exit_mode ?? 'fixed'] ?? EXIT_TEXT.fixed}</p>
        {s.sizing && (
          <p>Sized on signal date with capital {fmtMoney(s.sizing.capital)}, risk {s.sizing.risk_pct}%
            {s.sizing.effective_risk_pct !== s.sizing.risk_pct ? ` (effective ${s.sizing.effective_risk_pct}%, reduced regime)` : ''}.</p>
        )}
        {s.plan_now && s.plan_now.qty !== s.qty && (
          <p>With your current settings: {fmtQty(s.plan_now.qty, s.market)} {unit}, risk {fmtMoney(s.plan_now.risk_amount)}, value {fmtMoney(s.plan_now.position_value)}.</p>
        )}
        {s.costs_now && s.costs_now.total_usd > 0 && (
          <p className={clsx((s.costs_now.total_pct ?? 0) > 0.5 && 'text-amber-300')}>
            Round-trip costs ≈ ${s.costs_now.total_usd.toFixed(2)} ({(s.costs_now.total_pct ?? 0).toFixed(2)}% of the position{s.costs_now.fees_usd ? `: fees $${s.costs_now.fees_usd.toFixed(2)}` : ''}{s.costs_now.fx_usd ? `, currency $${s.costs_now.fx_usd.toFixed(2)}` : ''}){(s.costs_now.total_pct ?? 0) > 0.5 ? ' — high for this size' : ''}.
          </p>
        )}
        <p>The decision to enter is yours.</p>
      </div>

      <div className="mt-4 border-t border-zinc-800/80 px-5 py-3.5">
        {s.position ? (
          <Link to="/positions" className="text-sm text-accent underline underline-offset-2">
            {s.position.status === 'closed'
              ? <>Position closed: sold {fmtQty(s.position.qty, s.market)} at {fmtPrice(s.position.exit_price)}</>
              : <>Position open: {fmtQty(s.position.qty, s.market)} at {fmtPrice(s.position.entry)}</>}
          </Link>
        ) : <BuyForm signal={s} today={todayLocal()} />}
      </div>
    </section>
  )
}
