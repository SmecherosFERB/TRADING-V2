import { useState, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { getRuns } from '../../lib/api'
import { fmtDateTime } from '../../lib/format'
import { MARKET_LABEL } from '../../lib/labels'
import type { Run } from '../../lib/types'
import { Badge, Button, Card, CardHeader, EmptyState } from '../ui'

type BarsReport = { sources: Record<string, number>; retried: number; seconds: number; skipped: { symbol: string; reason: string }[];
  skipped_count?: number; incomplete?: boolean }
const SOURCE_LABEL: Record<string, string> = { yahoo: 'Yahoo', stooq: 'Stooq', binance: 'Binance', binance_mirror: 'Binance mirror',
  'up to date': 'already up to date' }
const n = (x: number) => x.toLocaleString('en-US')

function BarsSummary({ b }: { b: BarsReport }) {
  return (
    <div className="space-y-1 text-zinc-400">
      <div><span className="text-zinc-300">Price data: </span>
        {Object.entries(b.sources).sort((x, y) => y[1] - x[1]).map(([k, v]) => `${SOURCE_LABEL[k] ?? k} ${n(v)}`).join(' · ')}</div>
      <div>{b.retried} retried after a pause · downloads took {Math.round(b.seconds)}s</div>
      {b.skipped.length > 0 && (
        <table aria-label="Skipped symbols" className="mt-1 text-left"><tbody>
          {b.skipped.map((x) => <tr key={x.symbol}><td className="pr-3 align-top font-medium text-amber-300">{x.symbol}</td><td>{x.reason}</td></tr>)}
        </tbody></table>
      )}
      {(b.skipped_count ?? 0) > b.skipped.length && <div>… and {b.skipped_count! - b.skipped.length} more</div>}
      {b.incomplete && <div className="text-amber-300">Many symbols were skipped — the app will try this session again within the hour.</div>}
    </div>
  )
}

function RunRow({ r, onLogs }: { r: Run; onLogs: (id: number) => void }) {
  const [open, setOpen] = useState(false)
  const dur = r.finished_at ? Math.round((Date.parse(r.finished_at) - Date.parse(r.started_at)) / 1000) : null
  const failed = (r.summary?.failed_symbols as string[] | undefined) ?? []
  const error = r.summary?.error as string | undefined
  const bars = r.summary?.bars as BarsReport | undefined
  return (
    <>
      <tr className="cursor-pointer border-b border-zinc-800/60 hover:bg-zinc-800/40" onClick={() => setOpen((o) => !o)}>
        <td className="px-4 py-2 text-zinc-400">#{r.id}</td>
        <td className="px-2 text-zinc-200">{MARKET_LABEL[r.market]}</td>
        <td className="px-2 text-zinc-400">{r.session_date}</td>
        <td className="px-2 text-zinc-400">{fmtDateTime(r.started_at)}</td>
        <td className="num px-2 text-zinc-400">{dur == null ? '—' : dur < 120 ? `${dur}s` : `${Math.round(dur / 60)} min`}</td>
        <td className="px-2"><Badge tone={r.status === 'ok' ? 'green' : r.status === 'failed' ? 'red' : 'amber'}>{r.status === 'ok' ? 'Succeeded' : r.status === 'failed' ? 'Failed' : 'Running'}</Badge></td>
        <td className="num px-2 text-zinc-400">{failed.length}</td>
        <td className="px-4 text-right"><Button variant="ghost" size="sm" onClick={(e) => { e.stopPropagation(); onLogs(r.id) }} className="text-accent">View logs</Button></td>
      </tr>
      {open && (
        <tr className="border-b border-zinc-800/60 bg-zinc-950/60">
          <td colSpan={8} className="space-y-2 px-4 py-3 text-xs">
            {error && <div className="text-rose-300">Error: {error}</div>}
            {bars ? <BarsSummary b={bars} /> : failed.length > 0 && <div className="text-zinc-400"><span className="text-zinc-300">Failed symbols:</span> {failed.join(', ')}</div>}
            <pre className="overflow-x-auto rounded-md bg-zinc-900 p-3 font-mono text-[11px] text-zinc-300">{JSON.stringify(r.summary, null, 2)}</pre>
          </td>
        </tr>
      )}
    </>
  )
}

export function RunsTab({ onLogs, action }: { onLogs: (id: number) => void; action?: ReactNode }) {
  const runs = useQuery({ queryKey: ['runs'], queryFn: getRuns })
  return (
    <Card>
      <CardHeader title="Runs" sub="Click a run for its full summary." right={action} />
      {!runs.data?.runs.length ? <EmptyState title="No runs yet" /> : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="border-b border-zinc-800 text-left text-xs text-zinc-500">
              <th className="px-4 py-2 font-medium">Run</th><th className="px-2 font-medium">Market</th>
              <th className="px-2 font-medium">Session</th><th className="px-2 font-medium">Started</th>
              <th className="px-2 font-medium">Duration</th><th className="px-2 font-medium">Status</th>
              <th className="px-2 font-medium">Skipped</th><th className="px-4"><span className="sr-only">Details</span></th></tr></thead>
            <tbody>{runs.data.runs.map((r) => <RunRow key={r.id} r={r} onLogs={onLogs} />)}</tbody>
          </table>
        </div>
      )}
    </Card>
  )
}
