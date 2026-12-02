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
