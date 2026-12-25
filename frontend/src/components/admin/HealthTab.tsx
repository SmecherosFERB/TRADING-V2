import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { ScrollText } from 'lucide-react'
import { getRuns, getSystem } from '../../lib/api'
import { fmtDateTime } from '../../lib/format'
import type { Market } from '../../lib/types'
import { Drawer } from '../Drawer'
import { SourcesCard } from '../SourcesCard'
import { Button } from '../ui'
import { BackupsCard } from './BackupsCard'
import { DataQualityTab } from './DataQualityTab'
import { LogsTab } from './LogsTab'
import { RunsTab } from './RunsTab'
import { SystemTab } from './SystemTab'

function Tile({ label, value, hint, tone }: { label: string; value: string; hint?: string; tone: 'ok' | 'warn' | 'idle' }) {
  return (
    <div className="surface px-4 py-3">
      <div className="flex items-center gap-2 text-xs text-zinc-400">
        <span className={clsx('size-2 rounded-full', tone === 'ok' ? 'bg-emerald-400' : tone === 'warn' ? 'bg-amber-400' : 'bg-zinc-600')} />
        {label}
      </div>
      <div className="mt-1 text-sm font-medium text-zinc-100">{value}</div>
      {hint && <div className="mt-0.5 text-xs text-zinc-500">{hint}</div>}
    </div>
  )
}

/** Is the app working? Latest runs, data sources, data quality and storage on one page; logs in a side panel. */
export function HealthTab({ runId, onRunId }: { runId: string | null; onRunId: (r: string | null) => void }) {
  const runs = useQuery({ queryKey: ['runs'], queryFn: getRuns })
  const sys = useQuery({ queryKey: ['system'], queryFn: getSystem })
  const [allLogs, setAllLogs] = useState(false)
  const logsOpen = allLogs || runId != null
  const close = () => { setAllLogs(false); onRunId(null) }
  const last = (m: Market) => runs.data?.runs.find((r) => r.market === m)
  const runTile = (m: Market, label: string) => {
    const r = last(m)
    if (runs.data?.running[m]) return <Tile label={label} value="Running now" tone="ok" />
    if (!r) return <Tile label={label} value="No run yet" tone="idle" />
    const stale = r.summary?.stale_data as string | undefined
    if (stale && r.status !== 'failed') return <Tile label={label} value="Stale price data" hint={stale} tone="warn" />
    const disputed = r.summary?.source_mismatch as string[] | undefined
    if (disputed?.length && r.status !== 'failed') return <Tile label={label} value="Price sources disagree" hint={disputed.join('; ')} tone="warn" />
    if (r.status === 'failed' && runs.data?.runs.some((x) => x.market === m && x.status === 'ok' && x.session_date === r.session_date))
      return <Tile label={label} value="Up to date" hint={`a repeated run on ${fmtDateTime(r.started_at)} did not finish; that day was already in`} tone="ok" />
    return <Tile label={label} value={r.status === 'ok' ? 'Last run succeeded' : r.status === 'failed' ? 'Last run failed' : 'Running'}
      hint={fmtDateTime(r.started_at)} tone={r.status === 'failed' ? 'warn' : 'ok'} />
  }
  const failing = runs.data?.sources.filter((s) => !s.ok) ?? []
  const next = [sys.data?.next_runs.stocks, sys.data?.next_runs.crypto].filter((x): x is string => !!x).sort((a, b) => Date.parse(a) - Date.parse(b))[0] ?? null
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {runTile('stocks', 'US stocks')}
        {runTile('crypto', 'Crypto')}
        <Tile label="Data sources" tone={failing.length ? 'warn' : runs.data?.sources.length ? 'ok' : 'idle'}
          value={failing.length ? `${failing.length} failing` : runs.data?.sources.length ? 'All responding' : 'Not queried yet'}
          hint={failing.length ? failing.map((s) => s.name).join(', ') : 'fallbacks take over automatically'} />
        <Tile label="Next run" tone="idle" value={next ? fmtDateTime(next) : '—'} hint="the schedule is in Settings → General" />
      </div>
      <RunsTab onLogs={(id) => onRunId(String(id))}
        action={<Button variant="secondary" size="sm" onClick={() => setAllLogs(true)}><ScrollText className="size-4" />All logs</Button>} />
      <div className="grid grid-cols-1 items-start gap-6 *:min-w-0 xl:grid-cols-2">
        <SourcesCard info={runs.data} />
        <DataQualityTab />
      </div>
      <BackupsCard />
      <SystemTab />
      <Drawer open={logsOpen} wide onClose={close} title={runId ? `Logs of run #${runId}` : 'All logs'}
        sub="Newest first. Click a line with ▸ for its error details.">
        <LogsTab runId={runId} onRunId={(r) => { if (r == null) { onRunId(null); setAllLogs(true) } else onRunId(r) }} />
      </Drawer>
    </div>
  )
}
