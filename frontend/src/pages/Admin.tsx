import type { ComponentType } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useSearchParams } from 'react-router'
import { motion } from 'motion/react'
import clsx from 'clsx'
import { Activity, Layers, PlugZap, SlidersHorizontal, Wallet } from 'lucide-react'
import { getRuns } from '../lib/api'
import { needsAttention } from '../lib/health'
import { SettingsTab } from '../components/admin/SettingsTab'
import { AlpacaTab } from '../components/admin/AlpacaTab'
import { StrategiesTab } from '../components/admin/StrategiesTab'
import { HealthTab } from '../components/admin/HealthTab'
import { AlertsCard } from '../components/admin/AlertsCard'
import { PasswordCard } from '../components/admin/PasswordCard'
import { focusRing } from '../components/ui'
import Settings from './Settings'

type Section = 'account' | 'strategies' | 'settings' | 'connections' | 'health'
const SECTIONS: { id: Section; label: string; icon: ComponentType<{ className?: string }>; title: string; sub: string }[] = [
  { id: 'account', label: 'Account', icon: Wallet, title: 'Account',
    sub: 'Your capital, the symbols you always want scanned, how much each strategy risks, and your own event dates.' },
  { id: 'strategies', label: 'Strategies', icon: Layers, title: 'Strategies',
    sub: 'Switch each strategy on or off and open its own settings. Nothing one strategy sets reaches another.' },
  { id: 'settings', label: 'Settings', icon: SlidersHorizontal, title: 'Settings',
    sub: 'Rules every strategy shares: schedule and universe, scoring, trade plan limits, costs, data checks and news vetoes.' },
  { id: 'connections', label: 'Connections', icon: PlugZap, title: 'Connections',
    sub: 'Alpaca paper trading, phone alerts, the optional Reddit key, the separate Crypto Pro app, and a password for the app.' },
  { id: 'health', label: 'Health', icon: Activity, title: 'Health',
    sub: 'Is the app working? Latest runs and their logs, data sources, data quality and storage.' },
]

/** Old ?tab= links (before the 5 sections) still land on the right place. */
const OLD: Record<string, Section> = {
  alpaca: 'connections', runs: 'health', logs: 'health', sources: 'health', quality: 'health', system: 'health',
}

export default function Admin() {
  const [params, setParams] = useSearchParams()
  const raw = params.get('tab') ?? 'account'
  const section: Section = (SECTIONS.some((s) => s.id === raw) ? raw : OLD[raw] ?? 'account') as Section
  const runId = params.get('run')
  const runs = useQuery({ queryKey: ['runs'], queryFn: getRuns })
  const attention = needsAttention(runs.data)
  const go = (s: Section, run?: string | null) => {
    const next = new URLSearchParams({ tab: s })
    if (run) next.set('run', run)
    setParams(next)
  }
  const cur = SECTIONS.find((s) => s.id === section)!
  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-[13.5rem_minmax(0,1fr)] lg:gap-10">
      <nav aria-label="Admin sections" className="min-w-0 lg:sticky lg:top-20 lg:self-start">
        <h1 className="sr-only px-3 text-xs font-medium text-zinc-500 lg:not-sr-only lg:mb-3 lg:block lg:px-3">Admin</h1>
        <ul className="-mx-1 flex gap-1 overflow-x-auto px-1 pb-1 lg:mx-0 lg:flex-col lg:overflow-visible lg:px-0 lg:pb-0">
          {SECTIONS.map((s) => {
            const active = s.id === section
            return (
              <li key={s.id} className="shrink-0">
                <button type="button" aria-current={active ? 'page' : undefined} onClick={() => go(s.id)}
                  className={clsx('relative flex w-full items-center gap-2.5 whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium transition-colors', focusRing,
                    active ? 'text-zinc-50' : 'text-zinc-400 hover:bg-zinc-800/40 hover:text-zinc-200')}>
                  {active && <motion.span layoutId="admin-nav" className="absolute inset-0 rounded-lg bg-zinc-800/70 ring-1 ring-inset ring-zinc-700/60"
                    transition={{ type: 'spring', stiffness: 500, damping: 40 }}>
                    <span className="absolute inset-y-2 left-0 w-0.5 rounded-full bg-accent max-lg:hidden" />
                  </motion.span>}
                  <s.icon className={clsx('relative size-4', active ? 'text-accent' : '')} />
                  <span className="relative">{s.label}</span>
                  {s.id === 'health' && attention && (
                    <span className="relative ml-auto size-2 rounded-full bg-amber-400" title="Something needs a look" aria-label="needs attention" />
                  )}
                </button>
              </li>
            )
          })}
        </ul>
      </nav>
      <section aria-labelledby="admin-title" className="min-w-0 space-y-6">
        <header>
          <h2 id="admin-title" className="text-2xl font-semibold tracking-tight text-zinc-50">{cur.title}</h2>
          <p className="mt-1 max-w-2xl text-sm text-zinc-400">{cur.sub}</p>
        </header>
        {section === 'account' && <Settings />}
        {section === 'strategies' && <StrategiesTab />}
        {section === 'settings' && <SettingsTab exclude={['Integrations']} />}
        {section === 'connections' && (
          <div className="space-y-6">
            <AlpacaTab />
            <AlertsCard />
            <SettingsTab only={['Integrations']} />
            <PasswordCard />
          </div>
        )}
        {section === 'health' && <HealthTab runId={runId} onRunId={(r) => go('health', r)} />}
      </section>
    </div>
  )
}
