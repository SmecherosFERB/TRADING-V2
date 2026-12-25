import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { getPortfolios, getPortfolioTrades, getPositions, getRegime, getRuns, getSignals } from '../lib/api'
import { TodayPlan } from '../components/TodayPlan'
import { ActionNeededCard } from '../components/ActionNeededCard'
import { actionOf, hasNoMoney, isWatchOnly } from '../components/ActionBadge'
import { TradesCard } from '../components/TradesCard'
import { ComingUpCard } from '../components/ComingUpCard'
import { FirstRunCard } from '../components/FirstRunCard'
import { SetupCard } from '../components/SetupCard'
import type { ActionKind, Market, Regime, Signal } from '../lib/types'
import { MARKET_LABEL } from '../lib/labels'
import { fmtDateTime } from '../lib/format'
import { RegimeCard } from '../components/RegimeCard'
import { CryptoTrendCard, MomentumPortfolioCard, CoreBookCard } from '../components/PortfolioCards'
import { SignalCards, SignalsTable } from '../components/SignalsTable'
import { groupBySymbol } from '../lib/group'
import { Button, Card, CardHeader, EmptyState, Segmented, Skeleton, ToggleChip, buttonClass } from '../components/ui'
import { Link } from 'react-router'
import { Search } from 'lucide-react'

type MarketFilter = 'all' | 'stocks' | 'crypto'
type Chip = 'buy' | 'short' | 'wait' | 'skip' | 'expired'
const CHIPS: { value: Chip; label: string; dot: 'green' | 'amber' | 'red' | 'violet' | undefined }[] = [
  { value: 'buy', label: 'Buy', dot: 'green' }, { value: 'short', label: 'Short', dot: 'violet' }, { value: 'wait', label: 'Wait', dot: 'amber' },
  { value: 'skip', label: 'Skip', dot: 'red' }, { value: 'expired', label: 'Expired', dot: undefined },
]
const chipOf = (a: ActionKind): Chip => (a === 'buy_half' ? 'buy' : a === 'short_half' ? 'short' : a)

const FOLD = 8
const REGIME_BLOCK = 'Market regime does not allow new entries'

/** When the regime blocks new longs, say so (and how many setups it held back) instead of an empty list. */
function PausedNotice({ market, regime, blocked, onShow }: { market: Market; regime: Regime; blocked: Signal[]; onShow: () => void }) {
  const label = `${MARKET_LABEL[market]} longs paused`
  return (
    <div className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-4">
      <div role="status" aria-label={label} className="space-y-1.5 text-sm">
        <div className="font-medium text-amber-200">{label} — market {regime.zone} (score {Math.round(regime.score)})</div>
        <p className="text-zinc-300">
          {blocked.length ? `${blocked.length} setup${blocked.length === 1 ? '' : 's'} fired today, but` : 'No setups fired today, and'} the app
          doesn't buy {market === 'crypto' ? 'coins' : 'stocks'} in this market state.
          {market === 'crypto' && ' Measured on crypto history: longs bought in this state earned about nothing over the last 3 years (−0.01R per trade), against +0.26R otherwise.'}
          {' '}Buying resumes on its own when the regime score climbs back above 40. Open positions keep their stops and SELL alerts.
        </p>
        {blocked.length > 0 && (
          <button type="button" onClick={onShow} className="text-xs font-medium text-amber-300 underline-offset-2 hover:underline">
            Show the {blocked.length} blocked signal{blocked.length === 1 ? '' : 's'}
          </button>
        )}
      </div>
    </div>
  )
}

export default function Today() {
  const regime = useQuery({ queryKey: ['regime'], queryFn: getRegime })
  const signals = useQuery({ queryKey: ['signals'], queryFn: () => getSignals() })
  const runs = useQuery({ queryKey: ['runs'], queryFn: getRuns })
  const [market, setMarket] = useState<MarketFilter>('all')
  const positions = useQuery({ queryKey: ['positions'], queryFn: getPositions })
  const portfolios = useQuery({ queryKey: ['portfolios'], queryFn: getPortfolios })
  const trades = useQuery({ queryKey: ['portfolio-trades'], queryFn: getPortfolioTrades,
    refetchInterval: (x) => ((runs.data?.running.stocks || runs.data?.running.crypto) && !x.state.data?.orders.length ? 10_000 : false) })
  const [statuses, setStatuses] = useState<Chip[]>(['buy', 'short', 'wait'])

  const [showAll, setShowAll] = useState(false)

  const rows = useMemo(
    () => groupBySymbol((signals.data ?? []).filter((s) => (market === 'all' || s.market === market) && statuses.includes(chipOf(actionOf(s))))),
    [signals.data, market, statuses],
  )
  const counts = useMemo(() => {
    const sets: Record<string, Set<string>> = {}  // stocks per chip: a symbol with two setups counts once
    for (const s of signals.data ?? []) if (market === 'all' || s.market === market) (sets[chipOf(actionOf(s))] ??= new Set()).add(`${s.market}|${s.symbol}`)
    return Object.fromEntries(Object.entries(sets).map(([k, v]) => [k, v.size]))
  }, [signals.data, market])
  const folded = !showAll && rows.length > FOLD + 2 && rows.every(hasNoMoney)     // no money on them: they don't need the whole page
  const shown = folded ? rows.slice(0, FOLD) : rows
  const watching = (signals.data ?? []).filter(isWatchOnly).length
  const lastRun = runs.data?.runs.filter((r) => r.status === 'ok' && r.finished_at).map((r) => r.finished_at!).sort().at(-1)
  const ran = (m: Market) => runs.data?.runs.some((r) => r.market === m && r.status === 'ok')
  const busy = runs.data?.running.stocks || runs.data?.running.crypto
  // one market that keeps failing must not hide what the other one found
  const fresh = signals.data && regime.isSuccess && !(regime.data?.stocks && regime.data.crypto) && !(ran('stocks') && ran('crypto')) && (busy || !signals.data.length)
  const toggle = (s: Chip) => setStatuses((x) => (x.includes(s) ? x.filter((y) => y !== s) : [...x, s]))
  const paused = (['stocks', 'crypto'] as const).flatMap((m) => {
    const r = regime.data?.[m]
    if (!r || r.entries !== 'no') return []
    const blocked = (signals.data ?? []).filter((s) => s.market === m && s.status === 'no_buy' && s.reasons.includes(REGIME_BLOCK))
    return [{ market: m, regime: r, blocked }]
  })

  if (fresh && runs.data) return <div className="space-y-4"><h1 className="sr-only">Today</h1><FirstRunCard runs={runs.data} /><SetupCard />{!!trades.data?.orders.length && !trades.data.waiting && <TradesCard />}</div>
  return (
    <div className="space-y-6">
      <h1 className="sr-only">Today</h1>
      {(!signals.data || !positions.data) && !signals.isError && !positions.isError && <Skeleton className="h-32" />}
      {signals.data && positions.data && (
        <TodayPlan positions={positions.data.open} signals={signals.data} regime={regime.data ?? undefined} portfolios={portfolios.data} orders={trades.data?.orders} checkedNext={trades.data?.checked_next} moneyWaiting={trades.data?.money_waiting ?? 0} />
      )}
      <ActionNeededCard positions={positions.data?.open ?? []} />
      <SetupCard />
      <TradesCard />
      {portfolios.data && (portfolios.data.momentum.stocks.enabled || portfolios.data.momentum.crypto.enabled || portfolios.data.core.enabled || portfolios.data.crypto_trend?.enabled) && (
        <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
          <CoreBookCard data={portfolios.data} />
          <div className="grid grid-cols-1 gap-4">
            <MomentumPortfolioCard data={portfolios.data} />
            <CryptoTrendCard data={portfolios.data} />
            <ComingUpCard />
          </div>
        </div>
      )}
      <div className="grid grid-cols-1 items-start gap-4 md:grid-cols-2">
        {(['stocks', 'crypto'] as const).map((m) => {
          const p = paused.find((x) => x.market === m)
          const notice = p && <PausedNotice {...p} onShow={() => { setMarket(m); setStatuses((x) => (x.includes('skip') ? x : [...x, 'skip'])) }} />
          const extra = notice
          return <RegimeCard key={m} market={m} regime={regime.data?.[m]} loading={regime.isLoading} extra={extra} attention={Boolean(p)} />
        })}
      </div>
      <Card>
        <CardHeader
          title={`Signals (${rows.length})`}
          sub={lastRun ? `Last successful run: ${fmtDateTime(lastRun)}` : 'No runs yet'}
          right={
            <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto sm:justify-end">
              <Link to="/look" className={buttonClass('secondary', 'sm')}><Search className="size-3.5" />Look up</Link>
              <Segmented value={market} onChange={setMarket}
                options={[{ value: 'all', label: 'All' }, { value: 'stocks', label: 'Stocks' }, { value: 'crypto', label: 'Crypto' }]} />
              <div className="flex flex-wrap gap-1.5">
                {CHIPS.map((c) => (
                  <ToggleChip key={c.value} pressed={statuses.includes(c.value)} onClick={() => toggle(c.value)} count={counts[c.value] ?? 0} dot={c.dot}>
                    {c.label}
                  </ToggleChip>
                ))}
              </div>
            </div>
          }
        />
        {watching > 0 && (
          <p role="note" className="border-b border-zinc-800/80 px-4 py-3 text-xs leading-relaxed text-zinc-400">
            <span className="font-semibold text-zinc-200">Watch only.</span> In our tests these signals did no better than random stocks or coins bought
            on the same day, so the app puts no money on them. It keeps tracking every one against such random picks; the live score is on
            the <Link to="/stats?view=signals" className="text-zinc-200 underline underline-offset-2">Stats page</Link>.
            Looking for a company yourself? <Link to="/look" className="text-zinc-200 underline underline-offset-2">Find</Link> lists the undervalued ones.
          </p>
        )}
        {signals.isLoading ? (
          <div className="space-y-2 p-4">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-10" />)}</div>
        ) : rows.length ? (
          <><SignalsTable signals={shown} /><SignalCards signals={shown} />
            {folded && <div className="border-t border-zinc-800/80 p-3 text-center"><Button size="sm" variant="ghost" onClick={() => setShowAll(true)}>Show all {rows.length}</Button></div>}</>
        ) : (
          <EmptyState title="No signals today">
            When the market offers no good setups, the app doesn't force signals. Check again after the next run.
          </EmptyState>
        )}
      </Card>
    </div>
  )
}
