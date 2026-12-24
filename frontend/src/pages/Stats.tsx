import { useState } from 'react'
import { StrategyPerformance } from '../components/StrategyPerformance'
import { AccountTestCard } from '../components/AccountTestCard'
import { ExpectCard } from '../components/ExpectCard'
import { MethodsCard } from '../components/MethodsCard'
import { JournalCard } from '../components/JournalCard'
import { ReadinessCard } from '../components/ReadinessCard'
import { useSearchParams } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { getStats } from '../lib/api'
import type { Agg } from '../lib/types'
import { fmtPct, fmtR } from '../lib/format'
import { MARKET_LABEL, SETUP_LABEL, STATUS_LABEL } from '../lib/labels'
import { EquityChart } from '../components/EquityChart'
import { Card, CardHeader, EmptyState, Segmented, Skeleton, Stat } from '../components/ui'
import { PerformanceCard } from '../components/PerformanceCard'
import { AnimatedNumber } from '../components/motion'
import { TradeTables } from '../components/TradeTables'
import { CalibrationCard, OutOfSampleCard } from '../components/ValidationCards'
import { getValidation } from '../lib/api'

function Breakdown({ title, rows, label }: { title: string; rows: Record<string, Agg>; label: (k: string) => string }) {
  const entries = Object.entries(rows)
  return (
    <Card>
      <CardHeader title={title} />
      {!entries.length ? <EmptyState title="No data" /> : (
        <div className="overflow-x-auto"><table className="w-full text-sm max-[359px]:text-xs">
          <thead><tr className="border-b border-zinc-800 text-left text-xs text-zinc-500">
            <th className="px-4 py-2 font-medium"><span className="sr-only">Group</span></th><th className="px-2 text-right font-medium">Trades</th>
            <th className="px-2 text-right font-medium">Win %</th><th className="px-4 text-right font-medium">Expectancy</th></tr></thead>
          <tbody>
            {entries.map(([k, a]) => (
              <tr key={k} className="border-b border-zinc-800/60">
                <td className="px-4 py-2 text-zinc-200">{label(k)}</td>
                <td className="num px-2 text-right text-zinc-400">{a.n}</td>
                <td className="num px-2 text-right text-zinc-300">{fmtPct(a.win_rate)}</td>
                <td className={`num px-4 text-right ${(a.expectancy ?? 0) > 0 ? 'text-emerald-400' : 'text-rose-400'}`}>{fmtR(a.expectancy)}</td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}
    </Card>
  )
}

function TrustSection({ market, setup }: { market: 'stocks' | 'crypto'; setup: string }) {
  const q = useQuery({ queryKey: ['validation', market], queryFn: () => getValidation(market) })
  if (q.isError && !q.data) return <Card><EmptyState title="Could not load the trust checks">{(q.error as Error).message}</EmptyState></Card>
  if (!q.data) return <Skeleton className="h-48" />
  const names = Object.keys(q.data.setups)
  const pick = setup && q.data.setups[setup] ? setup : names.find((n) => q.data.setups[n].calibration.length) ?? names[0]
  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-base font-semibold text-zinc-100">Can I trust the numbers? <span className="text-sm font-normal text-zinc-400">({MARKET_LABEL[market]})</span></h2>
        <p className="text-sm text-zinc-400">History split by period, and whether the win rates the app shows come true.</p>
      </div>
      <OutOfSampleCard data={q.data} />
      <CalibrationCard backtest={pick ? q.data.setups[pick].calibration : []} live={q.data.live_calibration}
        setupLabel={pick ? SETUP_LABEL[pick] ?? pick : 'All setups'} />
    </div>
  )
}

type View = 'plan' | 'signals'

export default function Stats() {
  const [params, setParams] = useSearchParams()
  const view: View = params.get('view') === 'signals' ? 'signals' : 'plan'
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-zinc-50">Does it work?</h1>
          <p className="text-sm text-zinc-500">{view === 'plan' ? 'The portfolios that get your money: live, in tests, and what was tried and dropped.' : 'The daily buy signals. They get no money unless you switch it on; each one is tracked on its own to target, stop or expiry.'}</p>
        </div>
        <Segmented value={view} onChange={(v: View) => setParams(v === 'plan' ? {} : { view: v }, { replace: true })}
          options={[{ value: 'plan', label: 'Your plan' }, { value: 'signals', label: 'Daily signals' }]} />
      </div>
      {view === 'plan' ? <><StrategyPerformance show="plan" /><ExpectCard /><ReadinessCard /><AccountTestCard /><MethodsCard /></> : <DailySignals />}
    </div>
  )
}

function DailySignals() {
  const [market, setMarket] = useState<'' | 'stocks' | 'crypto'>('')
  const [setup, setSetup] = useState('')
  const q = useQuery({ queryKey: ['stats', market, setup], queryFn: () => getStats({ market, setup }) })
  const s = q.data
  const cum = s?.equity.length ? s.equity[s.equity.length - 1].cum_r : 0
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap gap-2">
        <Segmented value={market} onChange={setMarket}
          options={[{ value: '', label: 'All' }, { value: 'stocks', label: 'Stocks' }, { value: 'crypto', label: 'Crypto' }]} />
          <select value={setup} onChange={(e) => setSetup(e.target.value)} aria-label="Setup"
            className="rounded-lg border border-zinc-800 bg-zinc-900 px-2 py-1 text-xs text-zinc-300">
            <option value="">All setups</option>
            {Object.entries(SETUP_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
      </div>
      <StrategyPerformance show="signals" />
      <JournalCard />
      {q.isError && !s ? <Card><EmptyState title="Could not load stats">{(q.error as Error).message}</EmptyState></Card> : q.isLoading || !s ? <Skeleton className="h-64" /> : (
        <>
          <Card className="grid grid-cols-2 gap-4 p-4 sm:grid-cols-3 lg:grid-cols-6">
            <Stat label="Closed signals" value={<AnimatedNumber value={s.overall.n} />} />
            <Stat label="Win rate" value={fmtPct(s.overall.win_rate)} />
            <Stat label="Expectancy" value={fmtR(s.overall.expectancy)} tone={(s.overall.expectancy ?? 0) > 0 ? 'green' : s.overall.expectancy == null ? undefined : 'red'} />
            <Stat label="Cumulative R" value={fmtR(cum)} tone={cum > 0 ? 'green' : cum < 0 ? 'red' : undefined} />
            <Stat label="Not triggered" value={<AnimatedNumber value={s.overall.not_triggered} />} />
            <Stat label="In progress" value={<AnimatedNumber value={s.overall.open} />} />
          </Card>
          <TradeTables market={market} setup={setup} />
          <TrustSection market={market || 'stocks'} setup={setup} />
          {s.overall.n === 0 ? (
            <Card><EmptyState title="Stats appear as signals close">
              Every Confirmed or Watch signal is tracked daily until it hits the target, the stop, or expires after 20 days.
            </EmptyState></Card>
          ) : (
            <>
              <Card><CardHeader title="Cumulative R over time" /><div className="p-2"><EquityChart data={s.equity} /></div></Card>
              <PerformanceCard market={market} setup={setup} />
              <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
                <Breakdown title="By status (Confirmed vs Watch)" rows={s.by_status} label={(k) => STATUS_LABEL[k] ?? k} />
                <Breakdown title="By setup" rows={s.by_setup} label={(k) => SETUP_LABEL[k] ?? k} />
                <Breakdown title="By market" rows={s.by_market} label={(k) => MARKET_LABEL[k] ?? k} />
                <Breakdown title="By market regime" rows={s.by_zone} label={(k) => k} />
                <Breakdown title="Vetoed vs not vetoed" rows={s.by_veto ?? {}}
                  label={(k) => (k === 'vetoed' ? 'Vetoed (would have)' : 'Not vetoed')} />
              </div>
            </>
          )}
        </>
      )}
    </div>
  )
}
