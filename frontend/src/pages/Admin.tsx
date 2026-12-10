import { useQuery } from '@tanstack/react-query'
import { useSearchParams } from 'react-router'
import { getRuns } from '../lib/api'
import { LogsTab } from '../components/admin/LogsTab'
import { RunsTab } from '../components/admin/RunsTab'
import { SettingsTab } from '../components/admin/SettingsTab'
import { SystemTab } from '../components/admin/SystemTab'
import { DataQualityTab } from '../components/admin/DataQualityTab'
import { AlpacaTab } from '../components/admin/AlpacaTab'
import { StrategiesTab } from '../components/admin/StrategiesTab'
import { SourcesCard } from '../components/SourcesCard'
import { Segmented } from '../components/ui'
import Settings from './Settings'

type Tab = 'account' | 'strategies' | 'settings' | 'alpaca' | 'runs' | 'logs' | 'sources' | 'quality' | 'system'
// what you change first, then the diagnostics
const TABS: { value: Tab; label: string }[] = [
  { value: 'account', label: 'Account' }, { value: 'strategies', label: 'Strategies' },
  { value: 'settings', label: 'Advanced settings' }, { value: 'alpaca', label: 'Alpaca' },
  { value: 'runs', label: 'Runs' }, { value: 'logs', label: 'Logs' }, { value: 'sources', label: 'Sources' },
  { value: 'quality', label: 'Data quality' }, { value: 'system', label: 'System' },
]

export default function Admin() {
  const [params, setParams] = useSearchParams()
  const tab = (params.get('tab') as Tab) || 'account'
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
      {tab === 'account' && <Settings />}
      {tab === 'strategies' && <StrategiesTab />}
      {tab === 'logs' && <LogsTab runId={runId} onRunId={(r) => go('logs', r)} />}
      {tab === 'runs' && <RunsTab onLogs={(id) => go('logs', String(id))} />}
      {tab === 'sources' && <SourcesCard info={runs.data} />}
      {tab === 'quality' && <DataQualityTab />}
      {tab === 'alpaca' && <AlpacaTab />}
      {tab === 'settings' && <SettingsTab />}
      {tab === 'system' && <SystemTab />}
    </div>
  )
}
