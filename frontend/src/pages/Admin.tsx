import { useQuery } from '@tanstack/react-query'
import { useSearchParams } from 'react-router'
import { getRuns } from '../lib/api'
import { LogsTab } from '../components/admin/LogsTab'
import { RunsTab } from '../components/admin/RunsTab'
import { SettingsTab } from '../components/admin/SettingsTab'
import { SystemTab } from '../components/admin/SystemTab'
import { DataQualityTab } from '../components/admin/DataQualityTab'
import { SourcesCard } from '../components/SourcesCard'
import { Segmented } from '../components/ui'

type Tab = 'logs' | 'runs' | 'sources' | 'quality' | 'settings' | 'system'
const TABS: { value: Tab; label: string }[] = [
  { value: 'logs', label: 'Logs' }, { value: 'runs', label: 'Runs' }, { value: 'sources', label: 'Sources' },
  { value: 'quality', label: 'Data quality' },
  { value: 'settings', label: 'Settings' }, { value: 'system', label: 'System' },
]

export default function Admin() {
  const [params, setParams] = useSearchParams()
  const tab = (params.get('tab') as Tab) || 'logs'
  const runId = params.get('run')
  const runs = useQuery({ queryKey: ['runs'], queryFn: getRuns })
  const go = (t: Tab, run?: string | null) => {
    const next = new URLSearchParams({ tab: t })
    if (run) next.set('run', run)
    setParams(next)
  }
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-semibold text-zinc-50">Admin</h1>
        <div className="-m-1 overflow-x-auto p-1"><Segmented value={tab} options={TABS} onChange={(t) => go(t)} /></div>
      </div>
      {tab === 'logs' && <LogsTab runId={runId} onRunId={(r) => go('logs', r)} />}
      {tab === 'runs' && <RunsTab onLogs={(id) => go('logs', String(id))} />}
      {tab === 'sources' && <SourcesCard info={runs.data} />}
      {tab === 'quality' && <DataQualityTab />}
      {tab === 'settings' && <SettingsTab />}
      {tab === 'system' && <SystemTab />}
    </div>
  )
}
