import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import clsx from 'clsx'
import { getPortfolios } from '../lib/api'
import type { LivePortfolio, MomentumMarket, Portfolios } from '../lib/types'
import { fmtPrice } from '../lib/format'
import { ASSET_NAME } from '../lib/labels'
import { Badge, Card, CardHeader, Skeleton } from './ui'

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
      <Badge tone={supported ? (label ? 'blue' : 'green') : label?.includes('supported') ? 'blue' : 'amber'}>{label ?? (supported ? 'Supported by our check' : 'Not supported by our check')}</Badge>
    </span>
  )
}

function MomentumMarketBlock({ label, m, research }: { label: string; m: MomentumMarket & { live?: LivePortfolio }; research: Portfolios['momentum']['stocks_research'] }) {
  if (!m.enabled) return null
  const rival = label === 'Crypto' ? 'Bitcoin, just held' : 'the whole universe'
  const ev = `Older years ${pct(research.older_cagr)} a year vs ${pct(research.universe_older_cagr)} for ${rival}; recent ${pct(research.recent_cagr)} vs ${pct(research.universe_recent_cagr)}. Worst fall ${pct(research.max_dd)}.`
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

/** A weight as a bar, with a tick where the next check would put it at today's prices. */
function WeightBar({ now, next }: { now: number; next: number }) {
  const w = (x: number) => `${Math.min(100, x * 100 / 0.6)}%`                       // full width = 60% of the book
  return (
    <div className="relative h-1.5 w-full min-w-16 rounded-full bg-zinc-800" aria-hidden>
      <div className="h-full rounded-full bg-accent" style={{ width: w(now) }} />
      {Math.abs(next - now) >= 0.005 && <span className="absolute -top-0.5 h-2.5 w-0.5 rounded bg-zinc-200" style={{ left: w(next) }} />}
    </div>
  )
}

/** The same rules on data they were never tuned on, next to what anyone could hold instead. */
function LongRecord({ title, since, rows, note }: { title: string; since: string; rows: (readonly [string, number, number])[]; note: string | string[] }) {
  return (
    <details className="text-xs text-zinc-400">
      <summary className="cursor-pointer select-none hover:text-zinc-200">{title}</summary>
      <table aria-label={since} className="mt-2 w-full">
        <thead className="text-zinc-500"><tr><th className="py-1 text-left font-medium">{since}, after costs</th>
          <th className="py-1 text-right font-medium">A year</th><th className="py-1 text-right font-medium">Worst drop</th></tr></thead>
        <tbody>{rows.map(([name, year, worst]) => (
          <tr key={name}><td className="py-0.5">{name}</td><td className="num py-0.5 text-right">{pct(year)}</td>
            <td className="num py-0.5 text-right">{pct(worst)}</td></tr>))}</tbody>
      </table>
      {[note].flat().map((x) => <p key={x} className="mt-2 max-w-prose text-zinc-500">{x}</p>)}
    </details>
  )
}

export function CoreBookCard({ data }: { data?: Portfolios }) {
  const q = useQuery({ queryKey: ['portfolios'], queryFn: getPortfolios, enabled: !data })
  const d = data ?? q.data
  if (!d) return <Skeleton className="h-48" />
  const t = d.core
  if (!t.enabled) return null
  const r = t.research
  const ev = `On its own: Sharpe above T-bills ${r.older_sharpe.toFixed(2)} (older) and ${r.recent_sharpe.toFixed(2)} (recent) vs ${r.bh_older_sharpe.toFixed(2)} and ${r.bh_recent_sharpe.toFixed(2)} for SPY; worst fall since 2007 ${pct(r.max_dd)} vs ${pct(r.bh_max_dd)}. It earns less than SPY; the whole account did better with it.`
  const share = (x: number) => `${(x * 100).toFixed(1)}%`
  const rows = t.assets.filter((a) => a.held || a.weight_next >= 0.005)
  const out = t.simple ? [] : t.assets.filter((a) => !rows.includes(a))
  const band = t.band ?? 0
  const changes = t.assets.filter((a) => a.symbol !== 'BIL' && (Math.abs(a.weight_next - a.weight) >= band || (a.held && a.weight_next === 0)))
  return (
    <Card>
      <CardHeader title="Core book"
        sub={`${t.simple ? 'The simple mix, as you chose: 60% US stocks, 40% medium US bonds, traded only when the split is 10 points off.'
          : 'US stocks, bonds, gold, commodities and coins, sized by trend and by how calm they are; the rest earns T-bill interest. Checked weekly.'} ${t.capital_pct}% of capital (${money(t.budget)}).`}
        right={t.simple ? undefined : <Evidence supported={r.supported} title={ev} />} />
      {!t.available ? <p className="p-4 text-sm text-zinc-500">Not enough price history yet — it fills in after the next runs.</p> : (
        <div className="space-y-2 p-4">
          <p className="text-xs text-zinc-500">Held since {day(t.rebalanced_on)} · next check {day(t.next_rebalance)} · invested {money(t.invested)} of {money(t.budget)}</p>
          {!!t.market_pct && <p className="text-xs text-zinc-400">{t.market_pct}% always stays in SPY, as you chose (<Link to="/stats" className="underline decoration-zinc-600 underline-offset-2 hover:text-zinc-200">what that changes</Link>). The test results are for the plan without it.</p>}
          <LiveLine live={t.live} />
          <table aria-label="Core book assets" className="w-full text-sm">
            <thead className="text-xs text-zinc-500"><tr><th className="py-1 text-left font-medium">Hold</th>
              <th className="hidden py-1 sm:table-cell"><span className="sr-only">Weight bar</span></th>
              <th className="py-1 pl-2 text-right font-medium">Weight</th>{!t.simple && <th className="py-1 pl-2 text-right font-medium">Trend</th>}
              <th className="py-1 pl-2 text-right font-medium">Amount</th></tr></thead>
            <tbody className="divide-y divide-zinc-800/60">{rows.map((a) => (
              <tr key={a.symbol}>
                <td className="py-1"><span className="font-medium text-zinc-100">{a.symbol}</span>
                  <span className="ml-1.5 text-xs max-[359px]:ml-0 max-[359px]:block text-zinc-500">{ASSET_NAME[a.symbol] ?? ''}{t.buy_as?.[a.symbol] && <span className="whitespace-nowrap">, bought as <b className="font-medium text-zinc-300">{t.buy_as[a.symbol]}</b></span>}</span></td>
                <td className="hidden w-1/4 px-3 sm:table-cell"><WeightBar now={a.weight} next={a.weight_next} /></td>
                <td className="num py-1 pl-2 text-right">{share(a.weight)}</td>
                {!t.simple && <td className="num whitespace-nowrap py-1 pl-2 text-right text-xs text-zinc-400" title="How many of its 1, 3, 6 and 12-month returns are positive">
                  {a.trend == null ? '—' : `${Math.round(a.trend * 4)} of 4`}</td>}
                <td className="num py-1 pl-2 text-right">{a.held ? money(a.amount) : '—'}</td>
              </tr>
            ))}</tbody>
          </table>
          {r.history && <LongRecord title={`How it did over ${r.history.years} years`} since={`Since ${r.history.from}`}
            rows={[['Core book', r.history.cagr, r.history.max_dd], ['60% stocks, 40% bonds', r.history.balanced_cagr, r.history.balanced_max_dd],
              ['US stocks', r.history.stocks_cagr, r.history.stocks_max_dd]]}
            note={['A backtest without coins, on older funds of the same markets before 2007. It protects in bad years and lags in good ones: since 2018 the 60/40 portfolio did better, and judged by its worst period the 60/40 was slightly ahead even without fees.',
              'Also checked on 1927 to 1986, US stocks only. Its stock rule gained about as much a year as holding, with a worst drop of 52% instead of 84%. Its trend rule makes drops smaller, but doesn’t add return.']} />}
          {out.length > 0 && <p className="text-xs text-zinc-500">Not held, trend down: {out.map((a) => a.symbol).join(', ')}.</p>}
          {changes.length > 0 && <p className="text-xs text-zinc-500">At today’s close the next check would change {changes.map((a) => `${a.symbol} to ${share(a.weight_next)}`).join(', ')}.</p>}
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
                <td className="num py-1 pl-3 text-right">{a.held ? money(a.amount) : ''}</td>
                <td className="num py-1 pl-3 text-right text-xs text-zinc-500">{fmtPrice(a.close)}</td>
              </tr>
            ))}</tbody>
          </table>
          {changes.length > 0 && <p className="text-xs text-zinc-500">Since the last check: {changes.map((a) => `${a.symbol}'s ${t.lookback_days}-day return turned ${a.return_now > 0 ? 'positive' : 'negative'}`).join(', ')}. That changes at the next check.</p>}
          {t.lookback_days === 28 && r.elsewhere && <LongRecord title={`The same rule on ${r.elsewhere.coins} other coins`} since={`Since ${r.elsewhere.from}`}
            rows={[['Held only in an uptrend', r.elsewhere.cagr, r.elsewhere.max_dd], ['Always held', r.elsewhere.held_cagr, r.elsewhere.held_max_dd]]}
            note="The 50 most traded coins of each day, dead ones included, without Bitcoin and Ethereum. The rule avoided most of the losses; in the last 3 years it still earned less than T-bills." />}
          <p className="text-xs text-zinc-500">Its own budget, separate from the Core book (which may hold a little BTC/ETH too).</p>
        </div>
      )}
    </Card>
  )
}
