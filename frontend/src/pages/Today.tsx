import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { getRegime, getRuns, getSignals } from '../lib/api'
import type { Status } from '../lib/types'
import { fmtDateTime } from '../lib/format'
import { STATUS_LABEL } from '../lib/labels'
import { RegimeCard } from '../components/RegimeCard'
import { SignalCards, SignalsTable } from '../components/SignalsTable'
import { Card, CardHeader, EmptyState, Segmented, Skeleton, ToggleChip } from '../components/ui'

type MarketFilter = 'all' | 'stocks' | 'crypto'

export default function Today() {
  const regime = useQuery({ queryKey: ['regime'], queryFn: getRegime })
  const signals = useQuery({ queryKey: ['signals'], queryFn: () => getSignals() })
  const runs = useQuery({ queryKey: ['runs'], queryFn: getRuns })
  const [market, setMarket] = useState<MarketFilter>('all')
  const [statuses, setStatuses] = useState<Status[]>(['confirmed', 'watch'])

  const rows = useMemo(
    () => (signals.data ?? []).filter((s) => (market === 'all' || s.market === market) && statuses.includes(s.status)),
    [signals.data, market, statuses],
  )
  const counts = useMemo(() => {
    const c: Record<string, number> = {}
    for (const s of signals.data ?? []) if (market === 'all' || s.market === market) c[s.status] = (c[s.status] ?? 0) + 1
    return c
  }, [signals.data, market])
  const lastRun = runs.data?.runs.find((r) => r.status === 'ok')
  const toggle = (s: Status) => setStatuses((x) => (x.includes(s) ? x.filter((y) => y !== s) : [...x, s]))

  return (
    <div className="space-y-6">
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
                {(['confirmed', 'watch', 'no_buy'] as Status[]).map((s) => (
                  <ToggleChip key={s} pressed={statuses.includes(s)} onClick={() => toggle(s)} count={counts[s] ?? 0}
                    dot={s === 'confirmed' ? 'green' : s === 'watch' ? 'amber' : 'red'}>
                    {STATUS_LABEL[s]}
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
