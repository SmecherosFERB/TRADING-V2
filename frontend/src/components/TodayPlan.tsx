import { Fragment, useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import type { Market, PortfolioOrder, Portfolios, Position, Regime, Signal } from '../lib/types'
import { ASSET_NAME, MARKET_LABEL } from '../lib/labels'
import { actionOf, hasNoMoney } from './ActionBadge'
import { Card } from './ui'

const usd = (x: number) => `$${Math.round(x).toLocaleString('en-US')}`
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

/** What to do today in a few lines, from data the page already has: sells, buys/shorts, paused markets, portfolios. */
export function TodayPlan({ positions, signals, regime, portfolios, orders = [], checkedNext, moneyWaiting = 0 }: {
  positions: Position[]; signals: Signal[]; regime: Partial<Record<Market, Regime | null>> | undefined; portfolios?: Portfolios; orders?: PortfolioOrder[]; checkedNext?: Record<string, string>; moneyWaiting?: number
}) {
  const sells = positions.flatMap((p) => p.alerts.filter((a) => a.level === 'sell' && !a.dismissed)
    .map((a) => ({ key: a.id, label: p.symbol, to: '/positions', note: `— ${a.text.replace(/^(SELL|COVER)( HALF)? — /, '').split(' (')[0]}` })))
  const half = (s: Signal) => (actionOf(s).endsWith('_half') ? '(half size)' : undefined)
  const buys = signals.filter((s) => BUY.has(actionOf(s))).map((s) => ({ key: s.id, label: s.symbol, to: `/signal/${s.id}`, note: half(s) }))
  const shorts = signals.filter((s) => SHORT.has(actionOf(s))).map((s) => ({ key: s.id, label: s.symbol, to: `/signal/${s.id}`, note: half(s) }))
  const paused = (['stocks', 'crypto'] as const).filter((m) => regime?.[m]?.entries === 'no')
  const [now] = useState(() => Date.now())  // the moment the page opened: "due in 2 days" stays stable while it's open
  const short = (d?: string) => (d ? new Date(`${d}T12:00:00`).toLocaleDateString('en-US', { day: 'numeric', month: 'short' }) : '')
  const due = (d?: string) => !!d && (new Date(`${d}T23:59:59`).getTime() - now) / 86400000 <= 2
  const lines: ReactNode[] = []
  if (sells.length) lines.push(<>Sell: {names(sells)}</>)
  if (orders.length) {
    const list = (side: PortfolioOrder['side']) => [...new Set(orders.filter((o) => o.side === side).map((o) => o.symbol))].join(', ')
    lines.push(<>Portfolio trades to place: {[list('sell') && `sell ${list('sell')}`, list('buy') && `buy ${list('buy')}`].filter(Boolean).join('; ')}{orders.every((o) => checkedNext?.[o.key]) && <> — <b className="text-zinc-100">better wait for the new list after the next close</b></>}</>)
  }
  if (buys.length) lines.push(<>Buy: {names(buys)}</>)
  if (shorts.length) lines.push(<>Short: {names(shorts)}</>)
  // a market that pauses buys only matters while some signal could buy
  if (signals.some((s) => !hasNoMoney(s))) for (const m of paused) lines.push(<>{MARKET_LABEL[m]}: no new buys — market {regime?.[m]?.zone}</>)
  for (const [m, label] of [['stocks', 'stocks'], ['crypto', 'crypto']] as const) {
    const mo = portfolios?.momentum[m]
    if (mo?.enabled && mo.available) {
      lines.push(<>Momentum ({label}): {mo.cash ? 'in cash (market filter)' : `${mo.holdings?.length ?? 0} holdings`}
        {due(mo.next_rebalance) ? <> — <b className="text-zinc-100">rebalance {short(mo.next_rebalance)}</b></> : `, next rebalance ${short(mo.next_rebalance)}`}</>)
    }
  }
  const cb = portfolios?.core
  if (cb?.enabled && cb.available) {
    const held = cb.assets.filter((a) => a.held && a.symbol !== 'BIL')
    lines.push(<>Core book: {held.map((a) => `${ASSET_NAME[a.symbol] ?? a.symbol} ${Math.round(a.weight * 100)}%`).join(', ') || 'all in T-bills'}
      {due(cb.next_rebalance) ? <> — <b className="text-zinc-100">check {short(cb.next_rebalance)}</b></> : `, next check ${short(cb.next_rebalance)}`}</>)
  }
  const ct = portfolios?.crypto_trend
  if (ct?.enabled && ct.available) {
    const held = ct.assets.filter((a) => a.held)
    lines.push(<>Fast crypto trend: {held.map((a) => a.symbol).join(', ') || 'all cash'}
      {due(ct.next_rebalance) ? <> — <b className="text-zinc-100">check {short(ct.next_rebalance)}</b></> : `, next check ${short(ct.next_rebalance)}`}</>)
  }
  const quiet = !sells.length && !buys.length && !shorts.length && !orders.length
  return (
    <Card className="p-4">
      <section aria-label="Your plan for today" className="space-y-2">
        <h2 className="text-sm font-semibold text-zinc-100">Your plan for today</h2>
        {quiet && <p className="text-sm text-zinc-300">Nothing to do today: no sells, no buys.{moneyWaiting >= 1 && ` The ${usd(moneyWaiting)} you added is put to work at the next check.`}{moneyWaiting <= -1 && ` The next check sells for the ${usd(-moneyWaiting)} you took out.`}</p>}
        {lines.length > 0 && (
          <ul className="space-y-1 text-sm text-zinc-300">
            {lines.map((l, i) => <li key={i}>{l}</li>)}
          </ul>
        )}
      </section>
    </Card>
  )
}
