import { Fragment, type ReactNode } from 'react'
import { Link } from 'react-router'
import type { CoreTrend, Market, Position, Regime, Signal } from '../lib/types'
import { MARKET_LABEL } from '../lib/labels'
import { actionOf } from './ActionBadge'
import { Card } from './ui'

const BUY = new Set(['buy', 'buy_half'])
const SHORT = new Set(['short', 'short_half'])

function names(items: { key: string | number; label: string; to: string; note?: string }[]): ReactNode {
  return items.map((it, i) => (
    <Fragment key={it.key}>
      {i > 0 && ', '}
      <Link to={it.to} className="font-semibold text-zinc-100 underline-offset-2 hover:underline">{it.label}</Link>
      {it.note && ` ${it.note}`}
    </Fragment>
  ))
}

/** What to do today in a few lines, from data the page already has: sells, buys/shorts, paused markets, core trend. */
export function TodayPlan({ positions, signals, regime, core }: {
  positions: Position[]; signals: Signal[]; regime: Partial<Record<Market, Regime | null>> | undefined; core: CoreTrend | undefined
}) {
  const sells = positions.flatMap((p) => p.alerts.filter((a) => a.level === 'sell' && !a.dismissed)
    .map((a) => ({ key: a.id, label: p.symbol, to: '/positions', note: `— ${a.text.replace(/^(SELL|COVER)( HALF)? — /, '').split(' (')[0]}` })))
  const half = (s: Signal) => (actionOf(s).endsWith('_half') ? '(half size)' : undefined)
  const buys = signals.filter((s) => BUY.has(actionOf(s))).map((s) => ({ key: s.id, label: s.symbol, to: `/signal/${s.id}`, note: half(s) }))
  const shorts = signals.filter((s) => SHORT.has(actionOf(s))).map((s) => ({ key: s.id, label: s.symbol, to: `/signal/${s.id}`, note: half(s) }))
  const paused = (['stocks', 'crypto'] as const).filter((m) => regime?.[m]?.entries === 'no')
  const coins = core?.available ? core.coins : []
  const held = coins.filter((c) => c.weight)
  const cash = coins.filter((c) => !c.weight)
  const lines: ReactNode[] = []
  if (sells.length) lines.push(<>Sell: {names(sells)}</>)
  if (buys.length) lines.push(<>Buy: {names(buys)}</>)
  if (shorts.length) lines.push(<>Short: {names(shorts)}</>)
  for (const m of paused) lines.push(<>{MARKET_LABEL[m]}: no new buys — market {regime?.[m]?.zone}</>)
  if (coins.length) {
    const parts = [...held.map((c) => `${c.symbol} ${Math.round((c.weight ?? 0) * 100)}% of the core budget`),
      ...(cash.length ? [`${cash.map((c) => c.symbol).join(' and ')} in cash`] : [])]
    lines.push(<>Core trend: {parts.join(', ')}</>)
  }
  const quiet = !sells.length && !buys.length && !shorts.length
  return (
    <Card className="p-4">
      <section aria-label="Your plan for today" className="space-y-2">
        <h2 className="text-sm font-semibold text-zinc-100">Your plan for today</h2>
        {quiet && <p className="text-sm text-zinc-300">Nothing to do today: no sells, no buys.</p>}
        {lines.length > 0 && (
          <ul className="space-y-1 text-sm text-zinc-300">
            {lines.map((l, i) => <li key={i}>{l}</li>)}
          </ul>
        )}
      </section>
    </Card>
  )
}
