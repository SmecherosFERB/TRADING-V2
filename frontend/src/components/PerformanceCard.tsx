import clsx from 'clsx'
import { useQuery } from '@tanstack/react-query'
import { Download } from 'lucide-react'
import { getPerformance, reportUrl } from '../lib/api'
import { Card, CardHeader, EmptyState, Skeleton, Stat, buttonClass } from './ui'

const pct = (x: number | null | undefined) => (x == null ? '—' : `${x > 0 ? '+' : ''}${(x * 100).toFixed(1)}%`)
const num = (x: number | null | undefined, d = 2) => (x == null ? '—' : x.toFixed(d))

export function PerformanceCard({ market, setup }: { market?: string; setup?: string }) {
  const p = { market: market || undefined, setup: setup || undefined }
  const q = useQuery({ queryKey: ['performance', p.market, p.setup], queryFn: () => getPerformance(p) })
  const d = q.data
  return (
    <Card>
      <CardHeader title="If you had taken every signal"
        sub="On paper, each at its stored risk, in % of capital. Not your account, and not a reason to trade them: random stocks bought on the same days did about as well (see Strategies above)."
        right={d?.enough ? (
          <a href={reportUrl(p)} download className={buttonClass('secondary', 'sm')}>
            <Download className="size-3.5" />Download full report
          </a>
        ) : undefined} />
      {q.isPending ? <div className="p-4"><Skeleton className="h-24" /></div> : q.isError && !d ? (
        <EmptyState title="Could not load performance">{(q.error as Error).message}</EmptyState>
      ) : !d?.enough ? (
        <EmptyState title="Not enough data yet">Needs at least 5 closed signals (now {d?.n ?? 0}).</EmptyState>
      ) : (
        <div className="space-y-4 p-4">
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            <Stat label="Total return" value={pct(d.total_return)} tone={(d.total_return ?? 0) >= 0 ? 'green' : 'red'} />
            <Stat label="Max drawdown" value={pct(d.max_drawdown)} tone="red" />
            <Stat label="Sharpe / Sortino" value={`${num(d.sharpe)} / ${num(d.sortino)}`} />
            <Stat label="Profit factor" value={num(d.profit_factor)} />
            <Stat label="Longest win streak" value={d.win_streak} />
            <Stat label="Longest loss streak" value={d.loss_streak} />
            <Stat label="Best trade" value={`${num(d.best_r)}R`} />
            <Stat label="Worst trade" value={`${num(d.worst_r)}R`} />
          </div>
          {d.monthly && d.monthly.length > 0 && (
            <div>
              <div className="mb-1.5 text-xs font-medium text-zinc-400">Monthly returns</div>
              <div className="flex flex-wrap gap-1.5">
                {d.monthly.map((m) => (
                  <div key={m.month} className={clsx('rounded-lg px-2.5 py-1.5 text-xs ring-1 ring-inset',
                    m.ret >= 0 ? 'bg-emerald-500/10 text-emerald-300 ring-emerald-500/20' : 'bg-rose-500/10 text-rose-300 ring-rose-500/20')}>
                    <div className="text-zinc-400">{m.month}</div><div className="num font-medium">{pct(m.ret)}</div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </Card>
  )
}
