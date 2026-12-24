import { useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { getStrategyPerformance } from '../lib/api'
import type { Chance, LivePortfolio, StrategyPerf } from '../lib/types'
import { Badge, Card, CardHeader, Skeleton } from './ui'

const pct = (x: number | null | undefined) => (x == null ? '—' : Math.abs(x) < 0.0005 ? '0.0%' : `${x >= 0 ? '+' : '−'}${Math.abs(x * 100).toFixed(1)}%`)
/** Green or red, but plain for what rounds to nothing. */
const tint = (x: number | null | undefined) => (x == null || Math.abs(x) < 0.0005 ? 'text-zinc-300' : x > 0 ? 'text-emerald-300' : 'text-rose-300')
const r = (x: number | null | undefined) => (x == null ? '—' : `${x >= 0 ? '+' : '−'}${Math.abs(x).toFixed(2)}R`)
const day = (d?: string | null) => (d ? new Date(`${d}T12:00:00`).toLocaleDateString('en-US', { day: 'numeric', month: 'short', year: 'numeric' }) : '—')

/** On a phone a row is a small block: name and result, the verdict under them. The other columns need the width. */
const ROW = 'max-sm:grid max-sm:grid-cols-[minmax(0,1fr)_auto] max-sm:py-2'
const WIDE = 'max-sm:hidden px-3 py-2', LAST = 'px-3 py-2 max-sm:col-span-2 max-sm:pt-0'

const VERDICT: Record<StrategyPerf['verdict'], { label: string; tone: 'green' | 'red' | 'neutral' | 'amber' }> = {
  not_started: { label: 'No live results yet', tone: 'neutral' }, too_early: { label: 'Too early to judge', tone: 'amber' },
  making_money: { label: 'Making money', tone: 'green' }, losing: { label: 'Losing money', tone: 'red' },
  ahead: { label: 'Ahead of its benchmark', tone: 'green' }, behind: { label: 'Behind its benchmark', tone: 'red' },
}

/** Signals without money can't make or lose any; whether they beat random picks is said below the badge. */
const UNFUNDED: Partial<Record<StrategyPerf['verdict'], string>> = { too_early: 'Too early to judge', making_money: 'Up on paper', losing: 'Down on paper' }

/** A tiny line of the live results (cumulative R, or value), with the benchmark dashed for portfolios. */
export function MiniLine({ values, bench, label }: { values: number[]; bench?: number[]; label: string }) {
  if (values.length < 2) return <span className="text-xs text-zinc-600">—</span>
  const all = [...values, ...(bench ?? [])]
  const lo = Math.min(...all), hi = Math.max(...all), span = hi - lo || 1
  const path = (v: number[]) => v.map((x, i) => `${(i / (v.length - 1)) * 100},${28 - ((x - lo) / span) * 26}`).join(' ')
  const up = values[values.length - 1] >= values[0]
  return (
    <svg role="img" aria-label={label} viewBox="0 0 100 30" preserveAspectRatio="none" className="h-8 w-28">
      {bench && bench.length > 1 && <polyline points={path(bench)} fill="none" stroke="currentColor" strokeDasharray="2 2" className="text-zinc-600" strokeWidth="1" vectorEffect="non-scaling-stroke" />}
      <polyline points={path(values)} fill="none" stroke="currentColor" className={up ? 'text-emerald-400' : 'text-rose-400'} strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
    </svg>
  )
}

function Row({ s }: { s: StrategyPerf }) {
  const v = VERDICT[s.verdict]
  if (s.kind === 'portfolio') {
    const l = s.live as LivePortfolio
    return (
      <tr className={clsx(ROW, !s.enabled && 'opacity-80')}>
        <td className="px-3 py-2"><span className="font-medium text-zinc-100">{s.name}</span>{!s.enabled && <span className="ml-1.5 text-xs text-zinc-500">off</span>}
          <div className="text-xs text-zinc-500">portfolio · since {day(l.started_on)}</div></td>
        <td className={`${WIDE} text-xs text-zinc-400`}>{l.decisions} rebalance{l.decisions === 1 ? '' : 's'} · {l.days} {l.days === 1 ? 'day' : 'days'}</td>
        <td className="num px-3 py-2 text-right"><span className={tint(l.total_return)}>{pct(l.total_return)}</span>
          <div className="text-xs text-zinc-500">{l.benchmark} {pct(l.benchmark_return)}</div></td>
        <td className={`${WIDE} num text-right text-zinc-300`}>{pct(l.max_drawdown)}</td>
        <td className={`${WIDE} text-xs text-zinc-600`}>—</td>
        <td className={WIDE}><MiniLine label={`${s.name} live results`} values={l.points.map((p) => p.value)} bench={l.benchmark_points.map((p) => p.value)} /></td>
        <td className={LAST}><Badge tone={v.tone}>{v.label}</Badge>
          {s.warning && <div className="mt-1 max-w-56 text-xs text-amber-300">{s.warning}</div>}</td>
      </tr>
    )
  }
  const l = s.live as Exclude<StrategyPerf['live'], LivePortfolio>
  return (
    <tr className={clsx(ROW, !s.enabled && 'opacity-80')}>
      <td className="px-3 py-2"><span className="font-medium text-zinc-100">{s.name}</span>{!s.enabled && <span className="ml-1.5 text-xs text-zinc-500">off</span>}
        <div className="text-xs text-zinc-500">daily signals · since {day(l.first_signal)}</div></td>
      <td className={`${WIDE} text-xs text-zinc-400`}>{l.n} closed · {l.open} open</td>
      {l.n ? (<>
        <td className="num px-3 py-2 text-right"><span className={clsx(l.total_r >= 0 ? 'text-emerald-300' : 'text-rose-300')}>{r(l.total_r)}</span>
          <div className="text-xs text-zinc-500">{l.win_rate == null ? '—' : `${Math.round(l.win_rate * 100)}% wins`} · {r(l.expectancy)} a trade</div></td>
        <td className={`${WIDE} num text-right text-zinc-300`}>{r(l.max_drawdown_r)}</td>
      </>) : (<>
        <td className="px-3 py-2 text-right text-zinc-600">—</td><td className={`${WIDE} text-right text-zinc-600`}>—</td>
      </>)}
      <td className={`${WIDE} num text-xs text-zinc-400`}>{s.positions?.n ? <>{s.positions.n} · <span className={s.positions.total_pnl >= 0 ? 'text-emerald-300' : 'text-rose-300'}>{s.positions.total_pnl >= 0 ? '+' : '−'}${Math.abs(s.positions.total_pnl).toFixed(0)}</span></> : '—'}</td>
      <td className={WIDE}><MiniLine label={`${s.name} live results`} values={[0, ...l.points.map((p) => p.cum_r)]} /></td>
      <td className={LAST}>{s.money === false
        ? <><Badge tone="neutral">Watch only</Badge>{UNFUNDED[s.verdict] && <Badge tone="neutral" className="ml-1.5">{UNFUNDED[s.verdict]}</Badge>}</>
        : <Badge tone={v.tone}>{v.label}</Badge>}
        <ChanceLines s={s} />
        <HealthLine s={s} /></td>
    </tr>
  )
}

/** Signals next to random stocks or coins bought the same day: live once there are enough, else our backtest. */
function ChanceLines({ s }: { s: StrategyPerf }) {
  const line = (m: 'stocks' | 'crypto', c: Chance) => {
    if (c.live.verdict === 'too_early' && !c.backtest) return null
    const live = c.live.verdict !== 'too_early'
    const x = live ? c.live : c.backtest!
    const beats = c.live.verdict === 'beats_chance'
    return (
      <div key={m} className={clsx('mt-1 max-w-72 text-xs', beats ? 'text-emerald-300' : 'text-zinc-400')}>
        {m === 'stocks' ? 'Stocks' : 'Crypto'}, {live ? 'live' : 'backtest'}: {r(x.signal_r)} a trade, random picks {r(x.random_r)}
        {live ? (beats ? ': it beats chance' : ': no better than chance') : ` (live: ${c.live.n} of ${c.needed} trades)`}
        {beats && !c.money && '. You could put money on it (Admin → Strategies).'}
      </div>
    )
  }
  return s.chance ? <>{(['stocks', 'crypto'] as const).map((m) => line(m, s.chance![m]))}</> : null
}

/** All portfolios together, at the share of the capital each had: the record that shows if the app makes money. */
function AccountLine({ l }: { l: LivePortfolio }) {
  if (!l.started_on || l.total_return == null) return <p className="px-4 pb-3 text-sm text-zinc-400">The record of the whole account starts with the first saved portfolio decision.</p>
  return (
    <div className="flex flex-wrap items-center gap-x-6 gap-y-2 border-b border-zinc-800/80 px-4 py-4">
      <div><div className="text-xs text-zinc-400">All portfolios together, live since {day(l.started_on)}</div>
        <div className="num mt-0.5 text-2xl font-light text-zinc-50"><span className={tint(l.total_return)}>{pct(l.total_return)}</span>
          <span className="ml-3 text-sm text-zinc-400">SPY {pct(l.benchmark_return)}</span></div></div>
      <MiniLine label="Whole account live results" values={l.points.map((p) => p.value)} bench={l.benchmark_points.map((p) => p.value)} />
      <div className="text-xs text-zinc-400">Worst drop <span className="num text-zinc-200">{pct(l.max_drawdown)}</span><br />
        {l.verdict === 'too_early' ? `${l.days} ${l.days === 1 ? 'day' : 'days'}: too early to judge` : l.verdict === 'ahead' ? 'Ahead of SPY' : 'Behind SPY'}</div>
    </div>
  )
}

/** The health check of a signal strategy: paused (with why), or how far it is from being judged. */
function HealthLine({ s }: { s: StrategyPerf }) {
  if (!s.health) return null
  const paused = (['stocks', 'crypto'] as const).filter((m) => s.health![m].status === 'paused')
  if (paused.length) {
    return <div className="mt-1 space-y-0.5">{paused.map((m) => (
      <div key={m} title={s.health![m].reason ?? ''} className="text-xs text-rose-300">
        {s.health![m].pause_on ? 'Paused' : 'Would be paused (switch off)'} on {m}: live {r(s.health![m].live_r)} vs {r(s.health![m].backtest_r)} backtest</div>
    ))}</div>
  }
  const n = Math.max(s.health.stocks.n, s.health.crypto.n)
  return <div className="mt-1 text-xs text-zinc-500">{n >= 30 ? 'Health check: OK' : `Health check after 30 closed trades (${n} so far)`}</div>
}

/** Which strategy makes money live: every strategy side by side, judged only once it has enough results. */
export function StrategyPerformance({ show = 'all' }: { show?: 'all' | 'plan' | 'signals' }) {
  const q = useQuery({ queryKey: ['strategy-performance'], queryFn: getStrategyPerformance })
  if (q.isError) return null
  if (!q.data) return <Skeleton className="h-48" />
  // the plan: what gets money. The signals that only get watched have their own page.
  const rows = q.data.strategies.filter((s) => (show === 'all' ? true : show === 'signals' ? s.kind === 'signals' : s.kind === 'portfolio' ? s.enabled || s.live.points.length > 0 : s.money !== false))
  if (!rows.length) return null
  const inR = `Daily signals in R per trade (R = the amount risked), judged after ${q.data.min_trades} closed trades`
  const asReturn = `portfolios as a return next to their benchmark, judged after ${q.data.min_days} days`
  const what = rows.every((s) => s.kind === 'portfolio') ? `P${asReturn.slice(1)}` : rows.every((s) => s.kind === 'signals') ? inR : `${inR}; ${asReturn}`
  return (
    <Card>
      <CardHeader title={show === 'plan' ? 'Your portfolios, live' : show === 'signals' ? 'Signal strategies, live' : 'Strategies, live'}
        sub={`Real results since each one went live (not backtests). ${what}.`} />
      {show !== 'signals' && q.data.account && <AccountLine l={q.data.account} />}
      <div className="overflow-x-auto px-1 pb-2">
        <table aria-label="Strategies live results" className="w-full text-left text-sm max-sm:block sm:min-w-[900px]">
          <thead className="text-xs text-zinc-400 max-sm:hidden"><tr>
            <th className="px-3 py-1.5 font-medium">Strategy</th><th className="px-3 py-1.5 font-medium">Activity</th>
            <th className="px-3 py-1.5 text-right font-medium">Result</th><th className="px-3 py-1.5 text-right font-medium">Worst fall</th>
            <th className="px-3 py-1.5 font-medium">Your trades</th><th className="px-3 py-1.5 font-medium">Since start</th>
            <th className="px-3 py-1.5 font-medium">Verdict</th>
          </tr></thead>
          <tbody className="divide-y divide-zinc-800/70 max-sm:block">{rows.map((s) => <Row key={s.id} s={s} />)}</tbody>
        </table>
      </div>
    </Card>
  )
}
