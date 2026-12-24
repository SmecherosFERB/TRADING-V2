import { useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { getAccountTest } from '../lib/api'
import type { PeriodStats } from '../lib/types'
import { MiniLine } from './StrategyPerformance'
import { Badge, Card, CardHeader, Skeleton } from './ui'

const pct = (x: number | null | undefined) => (x == null ? '—' : `${x >= 0 ? '+' : '−'}${Math.abs(x * 100).toFixed(1)}%`)
const num = (x: number | null | undefined) => (x == null ? '—' : x.toFixed(2))
const year = (d: string) => d.slice(0, 4)
const SHOWN = ['Whole account (as configured)', 'SPY buy & hold', '60/40 SPY/IEF', 'Core book sleeve alone']
const LABEL: Record<string, string> = {
  'Whole account (as configured)': 'This app, standard settings', 'SPY buy & hold': 'SPY, buy and hold',
  '60/40 SPY/IEF': '60% SPY / 40% bonds', 'Core book sleeve alone': 'Core book alone',
}

/** Does the app, all strategies together, beat simply holding SPY? The honest backtest, with its verdict. */
export function AccountTestCard() {
  const q = useQuery({ queryKey: ['account-test'], queryFn: getAccountTest, staleTime: Infinity, retry: false })
  if (q.isError) return null
  const d = q.data
  if (!d) return <Skeleton className="h-56" />
  const rows = SHOWN.filter((k) => d.rows[k]).map((k) => [k, d.rows[k]] as const)
  const cell = (s: PeriodStats, strong?: boolean) => (
    <td className={clsx('num px-1.5 py-2 sm:px-3 text-right', strong && 'font-semibold text-zinc-50')}>{pct(s.cagr)}</td>)
  return (
    <Card>
      <CardHeader title={`Whole-account test, ${year(d.start)}–${year(d.end)}`}
        sub="All strategies together with your capital split, their limits and the cash budget, replayed on history — next to simply holding SPY."
        right={<Badge tone={d.beats_spy ? 'green' : 'amber'}>{d.beats_spy ? 'More return for its risk than SPY' : 'No better than SPY for its risk'}</Badge>} />
      <div className="space-y-3 p-4">
        <div className="flex flex-wrap items-center gap-4">
          <MiniLine values={d.curve.map((p) => p.v)} bench={d.spy_curve.map((p) => p.v)} label="Whole account vs SPY (dashed)" />
          <p className="max-w-2xl text-sm text-zinc-300">
            {d.beats_spy
              ? `Higher Sharpe than SPY in both periods (last 3 years ${num(d.rows['Whole account (as configured)']?.recent.sharpe)} vs ${num(d.rows['SPY buy & hold']?.recent.sharpe)}) and a smaller worst drop. In plain return SPY was ${(d.rows['SPY buy & hold']?.recent.cagr ?? 0) > (d.rows['Whole account (as configured)']?.recent.cagr ?? 0) ? 'ahead' : 'behind'} in the last 3 years: ${pct(d.rows['SPY buy & hold']?.recent.cagr)} a year vs ${pct(d.rows['Whole account (as configured)']?.recent.cagr)}. A backtest is not a forecast: paper-trade it before real money.`
              : 'Over the whole test it earned about as much as SPY with a smaller worst drop, but in the last 3 years its risk-adjusted return was lower — so, by the rule we fixed in advance, the app as a whole has not shown it beats holding SPY.'}
          </p>
        </div>
        <div className="overflow-x-auto">
          <table aria-label="Whole-account test" className="w-full text-sm">
            <thead className="text-xs text-zinc-500"><tr>
              <th className="px-1.5 sm:px-3 py-1.5 text-left font-medium"><span className="sr-only">What</span></th>
              <th className="px-1.5 sm:px-3 py-1.5 text-right font-medium">A year</th><th className="px-1.5 sm:px-3 py-1.5 text-right font-medium">Sharpe</th>
              <th className="px-1.5 sm:px-3 py-1.5 text-right font-medium">Sharpe, last 3 years</th><th className="px-1.5 sm:px-3 py-1.5 text-right font-medium">Worst drop</th>
              <th className="hidden px-3 py-1.5 text-right font-medium sm:table-cell">Worst year</th></tr></thead>
            <tbody className="divide-y divide-zinc-800/60">{rows.map(([k, r], i) => (
              <tr key={k} className={clsx(k.includes('alone') && 'text-zinc-400')}>
                <td className="px-1.5 sm:px-3 py-2 text-zinc-200">{LABEL[k] ?? k}</td>
                {cell(r.all, i === 0)}
                <td className="num px-1.5 sm:px-3 py-2 text-right">{num(r.all.sharpe)}</td>
                <td className="num px-1.5 sm:px-3 py-2 text-right">{num(r.recent.sharpe)}</td>
                <td className="num px-1.5 sm:px-3 py-2 text-right text-rose-300">{pct(r.all.max_drawdown)}</td>
                <td className="num hidden px-3 py-2 text-right sm:table-cell">{pct(r.all.worst_year)}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
        <ul className="space-y-1 text-xs text-zinc-500">
          {d.above_bills && (
            <li>Counting only what is above T-bill interest, its Sharpe was {num(d.above_bills.account.older)} in the older years and {num(d.above_bills.account.recent)} in the last three, SPY’s {num(d.above_bills.spy.older)} and {num(d.above_bills.spy.recent)}. {d.above_bills.core.recent < d.above_bills.spy.recent && `The lead comes from the small part in Bitcoin and Ethereum: the Core book alone had ${num(d.above_bills.core.older)} and ${num(d.above_bills.core.recent)}, no better than SPY.`}</li>
          )}
          {d.orders && d.orders.n > 1 && (
            <li>Most signals find no free cash, so luck decides which ones get in. Each number is the middle of {d.orders.n} replays with a random order: the Sharpe of the last 3 years ran from {num(d.orders.recent.low)} to {num(d.orders.recent.high)}. It was above SPY’s in {Math.round(d.orders.beat_spy_recent * 100)}% of them, the return in {Math.round(d.orders.recent_return_above_spy * 100)}%.</li>
          )}
          <li>Deflated Sharpe {d.deflated_sharpe.toFixed(2)}: the chance its true Sharpe is above zero after allowing for the {d.trials} variants we tried ({d.psr.toFixed(2)} before).</li>
          <li>Stocks: only the stocks that were really in the S&P 500 on each day{d.point_in_time ? '' : ' (not yet: today’s list)'}; free data covers about 89% of them, so some survivorship remains. Coins: every coin Binance listed at the time, the dead ones included.</li>
          {d.signals && d.taken > 0 && (
            <li>Signal trades: profit factor {d.signals.profit_factor?.toFixed(2) ?? '—'} (gross profit ÷ gross loss). Their worst drop was {pct(d.signals.monte_carlo.history)} of the account; shuffled into {d.signals.monte_carlo.runs.toLocaleString('en-US')} random orders it would typically be {pct(d.signals.monte_carlo.median)}, and {pct(d.signals.monte_carlo.worst_5pct)} in the worst 5%. {d.signals.monte_carlo.history < d.signals.monte_carlo.worst_5pct ? 'History was worse than that: losses come in clusters. Plan for the deeper one.' : 'Plan for that, not for the one history.'}</li>
          )}
          {d.edge && (
            <li>Is the edge luck? In {d.edge.rolling.windows} rolling {d.edge.rolling.years}-year periods the account had the higher Sharpe in {Math.round(d.edge.rolling.sharpe_share * 100)}% and the higher return in {Math.round(d.edge.rolling.return_share * 100)}%. Resampled {d.edge.bootstrap.runs.toLocaleString('en-US')} times, its Sharpe lead over SPY lies between {d.edge.bootstrap.p5.toFixed(2)} and {d.edge.bootstrap.p95.toFixed(2)} (90% range) — {d.edge.bootstrap.p5 > 0 ? 'unlikely to be luck' : 'it may be luck'}.</li>
          )}
          {d.cost_stress?.map((c) => (
            <li key={c.multiple} className={clsx(!c.beats_spy && 'text-amber-300/90')}>
              With trading costs ×{c.multiple}: {pct(c.cagr)} a year, Sharpe {c.sharpe_all.toFixed(2)}, last 3 years {c.sharpe_recent.toFixed(2)} — {c.beats_spy ? 'still more for its risk than SPY' : 'no longer more for its risk than SPY. Keep your real costs low (Go-live checklist).'}
            </li>
          ))}
          {d.robustness && (
            <li>Nearby settings: {d.robustness.beat} of {d.robustness.runs} still had more for their risk than SPY ({d.robustness.robust ? 'robust' : 'fragile — the result depends on the exact settings'}); across them Sharpe was at least {d.robustness.worst_sharpe.toFixed(2)} and the worst drop at most {pct(d.robustness.worst_dd)}.</li>
          )}
          {d.taken > 0 && <li>{d.taken} signal trades taken; {d.skipped_cash.toLocaleString('en-US')} skipped for lack of free cash (the portfolios hold most of the money).</li>}
          <li>Test run {d.generated}. A backtest is not a forecast.</li>
        </ul>
      </div>
    </Card>
  )
}
