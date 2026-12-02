import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { getRegime, getRuns, getSignals } from '../lib/api'
import type { Status } from '../lib/types'
import { fmtDateTime } from '../lib/format'
import { STATUS_LABEL } from '../lib/labels'
import { RegimeCard } from '../components/RegimeCard'
import { SignalsTable } from '../components/SignalsTable'
import { Card, CardHeader, EmptyState, Segmented, Skeleton } from '../components/ui'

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
          title={`Semnale (${rows.length})`}
          sub={lastRun ? `Ultima rulare reușită: ${fmtDateTime(lastRun.finished_at)}` : 'Nicio rulare încă'}
          right={
            <div className="flex flex-wrap items-center justify-end gap-2">
              <Segmented value={market} onChange={setMarket}
                options={[{ value: 'all', label: 'Toate' }, { value: 'stocks', label: 'Acțiuni' }, { value: 'crypto', label: 'Crypto' }]} />
              <div className="flex gap-1">
                {(['confirmed', 'watch', 'no_buy'] as Status[]).map((s) => (
                  <button key={s} onClick={() => toggle(s)}
                    className={`rounded-md px-2 py-1 text-xs ring-1 transition ${statuses.includes(s) ? 'bg-zinc-800 text-zinc-100 ring-zinc-600' : 'text-zinc-500 ring-zinc-800 hover:text-zinc-300'}`}>
                    {STATUS_LABEL[s]}
                  </button>
                ))}
              </div>
            </div>
          }
        />
        {signals.isLoading ? (
          <div className="space-y-2 p-4">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-10" />)}</div>
        ) : rows.length ? (
          <SignalsTable signals={rows} />
        ) : (
          <EmptyState title="Niciun semnal azi">
            Când piața nu oferă setup-uri bune, aplicația nu forțează semnale. Verifică din nou după următoarea rulare.
          </EmptyState>
        )}
      </Card>
    </div>
  )
}
