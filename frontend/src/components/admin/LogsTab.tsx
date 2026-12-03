import { useEffect, useState } from 'react'
import { useInfiniteQuery, useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { Download, X } from 'lucide-react'
import { getLogs, getRuns, logsExportUrl, type LogParams } from '../../lib/api'
import type { LogRow } from '../../lib/types'
import { Button, Card, EmptyState, Skeleton, focusRing } from '../ui'

const LEVEL_TONE: Record<string, string> = {
  ERROR: 'text-rose-300', CRITICAL: 'text-rose-300', WARNING: 'text-amber-300', INFO: 'text-zinc-300', DEBUG: 'text-zinc-500',
}
const select = 'rounded-lg border border-zinc-800 bg-zinc-900 px-2 py-1.5 text-xs text-zinc-200'

function Row({ r }: { r: LogRow }) {
  const [open, setOpen] = useState(false)
  return (
    <li className="border-b border-zinc-800/60">
      <button onClick={() => setOpen((o) => !o)} className={clsx('flex w-full items-start gap-3 px-4 py-1.5 text-left font-mono text-xs hover:bg-zinc-800/40', focusRing)}>
        <span className="shrink-0 text-zinc-500">{new Date(r.ts).toLocaleString('en-US', { month: 'short', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false })}</span>
        <span className={clsx('w-16 shrink-0 font-semibold', LEVEL_TONE[r.level])}>{r.level}</span>
        <span className="hidden w-32 shrink-0 truncate text-zinc-500 md:block">{r.logger}{r.market ? ` · ${r.market}#${r.run_id}` : ''}</span>
        <span className={clsx('min-w-0 flex-1 break-words', LEVEL_TONE[r.level])}>{r.message}</span>
        {r.traceback && <span className="shrink-0 text-zinc-500">{open ? '▾' : '▸'}</span>}
      </button>
      {open && r.traceback && (
        <pre className="overflow-x-auto bg-zinc-950 px-4 py-2 font-mono text-[11px] leading-relaxed text-rose-200/90">{r.traceback}</pre>
      )}
    </li>
  )
}

export function LogsTab({ runId, onRunId }: { runId: string | null; onRunId: (v: string | null) => void }) {
  const [level, setLevel] = useState('')
  const [market, setMarket] = useState('')
  const [search, setSearch] = useState('')
  const [q, setQ] = useState('')
  useEffect(() => { const t = setTimeout(() => setQ(search), 300); return () => clearTimeout(t) }, [search])
  const runs = useQuery({ queryKey: ['runs'], queryFn: getRuns })
  const active = !!runs.data && (runs.data.running.stocks || runs.data.running.crypto)
  const params: LogParams = { level: level || undefined, market: market || undefined, run_id: runId ?? undefined, q: q || undefined }
  const logs = useInfiniteQuery({
    queryKey: ['logs', params],
    queryFn: ({ pageParam }) => getLogs({ ...params, before_id: pageParam ? String(pageParam) : undefined }),
    initialPageParam: 0,
    getNextPageParam: (last) => (last.length >= 200 ? last[last.length - 1].id : undefined),
    refetchInterval: active ? 3000 : false,
  })
  const rows = logs.data?.pages.flat() ?? []
  return (
    <Card>
      <div className="flex flex-wrap items-center gap-2 border-b border-zinc-800 px-4 py-3">
        <select aria-label="Level" value={level} onChange={(e) => setLevel(e.target.value)} className={select}>
          <option value="">All levels</option><option value="INFO">Info+</option>
          <option value="WARNING">Warnings+</option><option value="ERROR">Errors</option>
        </select>
        <select aria-label="Market" value={market} onChange={(e) => setMarket(e.target.value)} className={select}>
          <option value="">All markets</option><option value="stocks">Stocks</option><option value="crypto">Crypto</option>
        </select>
        {runId && (
          <Button variant="secondary" size="sm" onClick={() => onRunId(null)} aria-label={`Clear run filter ${runId}`}>
            Run #{runId} <X className="size-3" />
          </Button>
        )}
        <input aria-label="Search logs" placeholder="Search…" value={search} onChange={(e) => setSearch(e.target.value)}
          className="min-w-40 flex-1 rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-1.5 text-xs text-zinc-100 outline-none focus:border-emerald-500" />
        {active && <span className="text-xs text-emerald-400">● live</span>}
        <a href={logsExportUrl(params)} download
          className="inline-flex items-center gap-2 rounded-lg px-3 py-1.5 text-sm font-medium text-zinc-300 transition hover:bg-zinc-800">
          <Download className="size-4" />Export
        </a>
      </div>
      {logs.isLoading ? <div className="p-4"><Skeleton className="h-40" /></div> : rows.length === 0 ? (
        <EmptyState title="No log entries" />
      ) : (
        <ul className="max-h-[65vh] overflow-y-auto">{rows.map((r) => <Row key={r.id} r={r} />)}</ul>
      )}
      {logs.hasNextPage && (
        <div className="border-t border-zinc-800 p-2 text-center">
          <Button variant="ghost" onClick={() => logs.fetchNextPage()} disabled={logs.isFetchingNextPage}>Load older</Button>
        </div>
      )}
    </Card>
  )
}
