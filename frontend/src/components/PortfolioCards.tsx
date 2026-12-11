import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import clsx from 'clsx'
import { getPortfolios } from '../lib/api'
import type { LivePortfolio, MomentumMarket, Portfolios } from '../lib/types'
import { fmtPrice } from '../lib/format'
import { Badge, Card, CardHeader, Skeleton } from './ui'

const ASSET_NAME: Record<string, string> = {
  SPY: 'US stocks', EFA: 'International stocks', EEM: 'Emerging markets', TLT: 'Long bonds', IEF: 'Medium bonds',
  GLD: 'Gold', DBC: 'Commodities', VNQ: 'Real estate', BTC: 'Bitcoin', ETH: 'Ethereum',
}
const money = (x?: number) => (x == null ? '—' : `$${x.toLocaleString('en-US', { maximumFractionDigits: 0 })}`)
const pct = (x: number) => `${x >= 0 ? '+' : '−'}${Math.abs(x * 100).toFixed(1)}%`
const day = (d?: string) => (d ? new Date(`${d}T12:00:00`).toLocaleDateString('en-US', { day: 'numeric', month: 'short' }) : '—')

/** The live record since the strategy's first saved decision (not a backtest). */
function LiveLine({ live }: { live?: LivePortfolio }) {
  if (!live) return null
  if (!live.started_on) return <p className="text-xs text-zinc-500">Live tracking starts with the next run.</p>
  const judged = live.verdict === 'ahead' || live.verdict === 'behind'
  return (
    <p className="text-xs text-zinc-400">
      Live since {day(live.started_on)}: <span className={clsx('num', (live.total_return ?? 0) >= 0 ? 'text-emerald-300' : 'text-rose-300')}>{pct(live.total_return ?? 0)}</span>
      {' '}vs {live.benchmark} <span className="num">{pct(live.benchmark_return ?? 0)}</span>
      {' · '}{judged ? (live.verdict === 'ahead' ? 'ahead' : 'behind') : 'too early to judge'}
    </p>
  )
}

/** Our pre-registered check, in one badge (the numbers are in the title). */
export function Evidence({ supported, title, label }: { supported: boolean; title: string; label?: string }) {
  return (
    <span title={title}>
      <Badge tone={label ? 'blue' : supported ? 'green' : 'amber'}>{label ?? (supported ? 'Supported by our check' : 'Not supported by our check')}</Badge>
    </span>
  )
}

function MomentumMarketBlock({ label, m, research }: { label: string; m: MomentumMarket & { live?: LivePortfolio }; research: Portfolios['momentum']['stocks_research'] }) {
  if (!m.enabled) return null
  const ev = `Older years ${pct(research.older_cagr)} a year vs ${pct(research.universe_older_cagr)} for the whole universe; recent ${pct(research.recent_cagr)} vs ${pct(research.universe_recent_cagr)}. Worst fall ${pct(research.max_dd)}.`
  return (
    <section aria-label={`Momentum ${label}`} className="space-y-2 px-4 py-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 className="text-sm font-semibold text-zinc-100">{label} <span className="font-normal text-zinc-500">
          · {m.settings?.capital_pct}% of capital ({money(m.budget)}) · next rebalance {day(m.next_rebalance)}</span></h4>
        <Evidence supported={research.supported} title={ev} />
      </div>
      <LiveLine live={m.live} />
      {m.available && !m.cash && m.vol_target != null && (m.exposure ?? 1) < 0.999 && (
        <p className="text-xs text-amber-300">Volatility brake: holding {Math.round((m.exposure ?? 1) * 100)}% of the budget, the rest in cash
          (the basket swung {Math.round((m.basket_vol ?? 0) * 100)}% a year over the last 6 months; target {Math.round(m.vol_target * 100)}%).</p>
      )}
      {m.available && !m.cash && m.vol_target != null && (m.exposure ?? 1) >= 0.999 && (
        <p className="text-xs text-zinc-500">Volatility brake on (target {Math.round(m.vol_target * 100)}% a year): not needed now, fully invested.</p>
      )}
      {!m.available ? <p className="text-sm text-zinc-500">Not enough price history yet — it fills in after the next runs.</p>
        : m.cash ? <p className="text-sm text-amber-300">In cash: the market is below its 200-day average (market filter).</p>
        : (
          <table aria-label={`Momentum ${label} holdings`} className="w-full text-sm">
            <thead className="text-xs text-zinc-500"><tr><th className="py-1 text-left font-medium">Hold</th>
              <th className="py-1 text-right font-medium">Return ({m.settings?.lookback_days}d)</th>
              <th className="py-1 text-right font-medium">Amount</th><th className="py-1 text-right font-medium">≈ Units</th></tr></thead>
            <tbody className="divide-y divide-zinc-800/60">{(m.holdings ?? []).map((h) => (
              <tr key={h.symbol}><td className="py-1 font-medium text-zinc-100">{h.symbol}</td>
                <td className="num py-1 text-right text-emerald-300">{pct(h.score)}</td>
                <td className="num py-1 text-right">{money(h.amount)}</td>
                <td className="num py-1 text-right text-zinc-400">{h.qty < 10 ? h.qty.toFixed(4) : Math.floor(h.qty)}</td></tr>
            ))}</tbody>
          </table>
        )}
      {m.available && (m.preview ?? []).some((p) => p.new) && (
        <p className="text-xs text-zinc-500">At today’s close the next rebalance would add {(m.preview ?? []).filter((p) => p.new).map((p) => p.symbol).join(', ')}.</p>
      )}
    </section>
  )
}

export function MomentumPortfolioCard({ data }: { data?: Portfolios }) {
  const q = useQuery({ queryKey: ['portfolios'], queryFn: getPortfolios, enabled: !data })
  const d = data ?? q.data
  if (!d) return <Skeleton className="h-48" />
  const mo = d.momentum
  if (!mo.stocks.enabled && !mo.crypto.enabled) return null
  return (
    <Card>
      <CardHeader title="Momentum portfolio" sub="Holds the strongest stocks and coins of the last months, equal weight; refreshed on a schedule."
        right={<Link to="/admin?tab=strategies" className="text-xs text-zinc-400 hover:text-zinc-200">Settings</Link>} />
      <div className="divide-y divide-zinc-800/70">
        <MomentumMarketBlock label="Stocks" m={mo.stocks} research={mo.stocks_research} />
        <MomentumMarketBlock label="Crypto" m={mo.crypto} research={mo.crypto_research} />
      </div>
    </Card>
  )
}

export function TrendPortfolioCard({ data }: { data?: Portfolios }) {
  const q = useQuery({ queryKey: ['portfolios'], queryFn: getPortfolios, enabled: !data })
  const d = data ?? q.data
  if (!d) return <Skeleton className="h-48" />
  const t = d.trend
  if (!t.enabled) return null
  const r = t.research
  const ev = `Sharpe ${r.older_sharpe.toFixed(2)} vs ${r.bh_older_sharpe.toFixed(2)} (older) and ${r.recent_sharpe.toFixed(2)} vs ${r.bh_recent_sharpe.toFixed(2)} (recent) for buy & hold; worst fall ${pct(r.max_dd)} vs ${pct(r.bh_max_dd)}.`
  const changes = t.assets.filter((a) => a.above_now !== a.held)
  return (
    <Card>
      <CardHeader title="Multi-asset trend"
        sub={`Each asset is held only while it is above its ${t.sma_days}-day average, equal shares; checked monthly. ${t.capital_pct}% of capital (${money(t.budget)}).`}
        right={<Evidence supported={r.supported} title={ev} />} />
      {!t.available ? <p className="p-4 text-sm text-zinc-500">Not enough price history yet — it fills in after the next runs.</p> : (
        <div className="space-y-2 p-4">
          <p className="text-xs text-zinc-500">Held since {day(t.rebalanced_on)} · next check {day(t.next_rebalance)} · invested {money(t.invested)} of {money(t.budget)}</p>
          <LiveLine live={t.live} />
          <table aria-label="Trend assets" className="w-full text-sm">
            <tbody className="divide-y divide-zinc-800/60">{t.assets.map((a) => (
              <tr key={a.symbol}>
                <td className="py-1"><span className="font-medium text-zinc-100">{a.symbol}</span>
                  <span className="ml-1.5 text-xs text-zinc-500">{ASSET_NAME[a.symbol] ?? ''}</span></td>
                <td className="py-1">{a.held ? <Badge tone="green">Held</Badge> : <Badge tone="neutral">Cash</Badge>}</td>
                <td className={clsx('num py-1 text-right text-xs', a.above_now ? 'text-emerald-300' : 'text-rose-300')}>
                  {pct(a.close / a.sma - 1)} vs average</td>
                <td className="num py-1 text-right">{a.held ? money(a.amount) : '—'}</td>
                <td className="num py-1 text-right text-xs text-zinc-500">{fmtPrice(a.close)}</td>
              </tr>
            ))}</tbody>
          </table>
          {changes.length > 0 && <p className="text-xs text-zinc-500">Since the last check: {changes.map((a) => `${a.symbol} is now ${a.above_now ? 'above' : 'below'} its average`).join(', ')} — that changes at the next check.</p>}
        </div>
      )}
    </Card>
  )
}

export function CryptoTrendCard({ data }: { data?: Portfolios }) {
  const q = useQuery({ queryKey: ['portfolios'], queryFn: getPortfolios, enabled: !data })
  const d = data ?? q.data
  if (!d) return <Skeleton className="h-48" />
  const t = d.crypto_trend
  if (!t?.enabled) return null
  const r = t.research
  const ev = `Sharpe ${r.older_sharpe.toFixed(2)} vs ${r.bh_older_sharpe.toFixed(2)} (older) and ${r.recent_sharpe.toFixed(2)} vs ${r.bh_recent_sharpe.toFixed(2)} (recent) for buy & hold of BTC + ETH; worst fall ${pct(r.max_dd)} vs ${pct(r.bh_max_dd)}.`
  const changes = t.assets.filter((a) => (a.return_now > 0) !== a.held)
  return (
    <Card>
      <CardHeader title="Fast crypto trend"
        sub={`Bitcoin and Ethereum, each held only while its ${t.lookback_days}-day return is positive; checked weekly. ${t.capital_pct}% of capital (${money(t.budget)}).`}
        right={<Evidence supported={r.supported} title={ev} />} />
      {!t.available ? <p className="p-4 text-sm text-zinc-500">Not enough price history yet — it fills in after the next runs.</p> : (
        <div className="space-y-2 p-4">
          <p className="text-xs text-zinc-500">Held since {day(t.rebalanced_on)} · next check {day(t.next_rebalance)} · invested {money(t.invested)} of {money(t.budget)}</p>
          <LiveLine live={t.live} />
          <table aria-label="Fast crypto trend coins" className="w-full text-sm">
            <tbody className="divide-y divide-zinc-800/60">{t.assets.map((a) => (
              <tr key={a.symbol}>
                <td className="py-1"><span className="font-medium text-zinc-100">{a.symbol}</span>
                  <span className="ml-1.5 text-xs text-zinc-500">{ASSET_NAME[a.symbol] ?? ''}</span></td>
                <td className="py-1">{a.held ? <Badge tone="green">Held</Badge> : <Badge tone="neutral">Cash</Badge>}</td>
                <td className={clsx('num py-1 text-right text-xs', a.return_now > 0 ? 'text-emerald-300' : 'text-rose-300')}>
                  {pct(a.return_now)} in {t.lookback_days} days</td>
                <td className="num py-1 text-right">{a.held ? money(a.amount) : '—'}</td>
                <td className="num py-1 text-right text-xs text-zinc-500">{fmtPrice(a.close)}</td>
              </tr>
            ))}</tbody>
          </table>
          {changes.length > 0 && <p className="text-xs text-zinc-500">Since the last check: {changes.map((a) => `${a.symbol}'s ${t.lookback_days}-day return turned ${a.return_now > 0 ? 'positive' : 'negative'}`).join(', ')}. That changes at the next check.</p>}
          <p className="text-xs text-zinc-500">Its own budget, separate from the multi-asset trend (which may hold BTC/ETH too, on its 200-day rule).</p>
        </div>
      )}
    </Card>
  )
}
