import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { getPositions, getRegime, getRuns, getSignals } from '../lib/api'
import { ActionNeededCard } from '../components/ActionNeededCard'
import { actionOf } from '../components/ActionBadge'
import type { ActionKind } from '../lib/types'
import { fmtDateTime } from '../lib/format'
import { RegimeCard } from '../components/RegimeCard'
import { SignalCards, SignalsTable } from '../components/SignalsTable'
import { Card, CardHeader, EmptyState, Segmented, Skeleton, ToggleChip } from '../components/ui'

type MarketFilter = 'all' | 'stocks' | 'crypto'
type Chip = 'buy' | 'short' | 'wait' | 'skip' | 'expired'
const CHIPS: { value: Chip; label: string; dot: 'green' | 'amber' | 'red' | 'violet' | undefined }[] = [
  { value: 'buy', label: 'Buy', dot: 'green' }, { value: 'short', label: 'Short', dot: 'violet' }, { value: 'wait', label: 'Wait', dot: 'amber' },
  { value: 'skip', label: 'Skip', dot: 'red' }, { value: 'expired', label: 'Expired', dot: undefined },
]
const chipOf = (a: ActionKind): Chip => (a === 'buy_half' ? 'buy' : a === 'short_half' ? 'short' : a)

export default function Today() {
  const regime = useQuery({ queryKey: ['regime'], queryFn: getRegime })
  const signals = useQuery({ queryKey: ['signals'], queryFn: () => getSignals() })
  const runs = useQuery({ queryKey: ['runs'], queryFn: getRuns })
  const [market, setMarket] = useState<MarketFilter>('all')
  const positions = useQuery({ queryKey: ['positions'], queryFn: getPositions })
  const [statuses, setStatuses] = useState<Chip[]>(['buy', 'short', 'wait'])

  const rows = useMemo(
    () => (signals.data ?? []).filter((s) => (market === 'all' || s.market === market) && statuses.includes(chipOf(actionOf(s)))),
    [signals.data, market, statuses],
  )
  const counts = useMemo(() => {
    const c: Record<string, number> = {}
    for (const s of signals.data ?? []) if (market === 'all' || s.market === market) { const k = chipOf(actionOf(s)); c[k] = (c[k] ?? 0) + 1 }
    return c
  }, [signals.data, market])
  const lastRun = runs.data?.runs.find((r) => r.status === 'ok')
  const toggle = (s: Chip) => setStatuses((x) => (x.includes(s) ? x.filter((y) => y !== s) : [...x, s]))

  return (
    <div className="space-y-6">
      <ActionNeededCard positions={positions.data?.open ?? []} />
      <div className="grid items-start gap-4 md:grid-cols-2">
        <RegimeCard market="stocks" regime={regime.data?.stocks} loading={regime.isLoading} />
        <RegimeCard market="crypto" regime={regime.data?.crypto} loading={regime.isLoading} />
      </div>
      <Card>
        <CardHeader
          title={`Signals (${rows.length})`}
          sub={lastRun ? `Last successful run: ${fmtDateTime(lastRun.finished_at)}` : 'No runs yet'}
          right={
            <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto sm:justify-end">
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
        {signals.isLoading ? (
          <div className="space-y-2 p-4">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-10" />)}</div>
        ) : rows.length ? (
          <><SignalsTable signals={rows} /><SignalCards signals={rows} /></>
        ) : (
          <EmptyState title="No signals today">
            When the market offers no good setups, the app doesn't force signals. Check again after the next run.
          </EmptyState>
        )}
      </Card>
    </div>
  )
}
