import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, getSystem, recomputeSetupStats } from '../../lib/api'
import { fmtDateTime } from '../../lib/format'
import type { Market } from '../../lib/types'
import { useToast } from '../Toast'
import { Button, Card, CardHeader, Skeleton, Stat } from '../ui'

const mb = (b: number) => `${(b / 1024 / 1024).toFixed(1)} MB`

export function SystemTab() {
  const qc = useQueryClient()
  const toast = useToast()
  const q = useQuery({ queryKey: ['system'], queryFn: getSystem, refetchInterval: 10000 })
  const m = useMutation({
    mutationFn: (market: Market) => recomputeSetupStats(market),
    onSuccess: () => { toast('Recompute started'); qc.invalidateQueries({ queryKey: ['runs'] }) },
    onError: (e) => toast(e instanceof ApiError && e.status === 409 ? 'A run is already in progress' : `Error: ${e.message}`, 'error'),
  })
  const s = q.data
  if (!s) return <Skeleton className="h-64" />
  return (
    <div className="space-y-5">
      <Card className="grid grid-cols-2 gap-4 p-4 sm:grid-cols-4">
        <Stat label="Version" value={s.version} />
        <Stat label="Data folder" value={mb(s.data_dir_bytes)} />
        <Stat label="Database" value={mb(s.db_bytes)} />
        <Stat label="Cached symbols" value={`${s.cached_symbols.stocks} / ${s.cached_symbols.crypto}`} hint="stocks / crypto" />
      </Card>
      <Card>
        <CardHeader title="Schedule" />
        <div className="grid grid-cols-1 gap-4 p-4 sm:grid-cols-3">
          <Stat label="Next stocks run" value={<span className="text-sm">{fmtDateTime(s.next_runs.stocks)}</span>} />
          <Stat label="Next crypto run" value={<span className="text-sm">{fmtDateTime(s.next_runs.crypto)}</span>} />
          <Stat label="Next catch-up check" value={<span className="text-sm">{fmtDateTime(s.next_runs.catch_up)}</span>} />
        </div>
      </Card>
      {s.setup_stats_counts && Object.keys(s.setup_stats_counts).length > 0 && (
        <Card>
          <CardHeader title="Universe cases per setup" sub="all = every market state · bull/bear = benchmark above/below its 200-day average" />
          <div className="overflow-x-auto"><table className="w-full text-sm">
            <thead><tr className="border-b border-zinc-800 text-left text-xs text-zinc-500">
              <th className="px-4 py-2 font-medium">Market</th><th className="px-2 font-medium">Setup</th>
              <th className="px-2 text-right font-medium">all</th><th className="px-2 text-right font-medium">bull</th>
              <th className="px-4 text-right font-medium">bear</th></tr></thead>
            <tbody>
              {Object.entries(s.setup_stats_counts).flatMap(([mk, setups]) => Object.entries(setups).map(([st, c]) => (
                <tr key={mk + st} className="border-b border-zinc-800/60">
                  <td className="px-4 py-1.5 text-zinc-300">{mk}</td><td className="px-2 text-zinc-300">{st}</td>
                  <td className="num px-2 text-right">{c.all ?? '—'}</td><td className="num px-2 text-right">{c.bull ?? '—'}</td>
                  <td className="num px-4 text-right">{c.bear ?? '—'}</td>
                </tr>
              )))}
            </tbody>
          </table></div>
        </Card>
      )}
      <Card>
        <CardHeader title="Universe statistics" sub="Historical odds across all symbols; refreshed weekly or when settings change." />
        <div className="space-y-3 p-4">
          {(['stocks', 'crypto'] as Market[]).map((mk) => (
            <div key={mk} className="flex flex-wrap items-center justify-between gap-2 text-sm">
              <span className="text-zinc-300">{mk === 'stocks' ? 'US stocks' : 'Crypto'}: <span className="text-zinc-500">last update {fmtDateTime(s.setup_stats_updated[mk])}</span></span>
              <Button variant="ghost" disabled={s.running[mk] || m.isPending} onClick={() => m.mutate(mk)}>
                {s.running[mk] ? 'Run in progress…' : 'Recompute now'}
              </Button>
            </div>
          ))}
        </div>
      </Card>
    </div>
  )
}
