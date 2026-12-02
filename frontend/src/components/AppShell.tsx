import { NavLink, Outlet } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { Activity } from 'lucide-react'
import { getHealth, getRuns } from '../lib/api'
import { RunButton } from './RunButton'

const links = [
  { to: '/', label: 'Azi' },
  { to: '/statistici', label: 'Statistici' },
  { to: '/setari', label: 'Setări' },
]

export function AppShell() {
  const runs = useQuery({
    queryKey: ['runs'], queryFn: getRuns,
    refetchInterval: (q) => (q.state.data && (q.state.data.running.stocks || q.state.data.running.crypto) ? 3000 : 30000),
  })
  const health = useQuery({ queryKey: ['health'], queryFn: getHealth, staleTime: Infinity })
  const failing = runs.data?.sources.filter((s) => !s.ok) ?? []
  return (
    <div className="min-h-screen">
      {health.data?.demo && (
        <div className="bg-amber-500/15 py-1 text-center text-xs font-medium text-amber-300">DATE DEMO — semnale fictive, doar pentru test</div>
      )}
      <header className="sticky top-0 z-10 border-b border-zinc-800/80 bg-zinc-950/80 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center gap-6 px-4 py-3">
          <div className="flex items-center gap-2 font-semibold tracking-tight text-zinc-100">
            <Activity className="size-5 text-emerald-400" /> TRADING-V2
          </div>
          <nav className="flex gap-1">
            {links.map((l) => (
              <NavLink key={l.to} to={l.to} end
                className={({ isActive }) => clsx('rounded-md px-3 py-1.5 text-sm transition',
                  isActive ? 'bg-zinc-800 text-white' : 'text-zinc-400 hover:text-zinc-200')}>
                {l.label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-3">
            <span title={failing.length ? failing.map((s) => `${s.name}: ${s.last_error}`).join('\n') : 'Toate sursele răspund'}
              className={clsx('hidden items-center gap-1.5 text-xs sm:flex', failing.length ? 'text-amber-400' : 'text-zinc-500')}>
              <span className={clsx('size-2 rounded-full', failing.length ? 'bg-amber-400' : 'bg-emerald-500')} />
              {failing.length ? `${failing.length} surse cu probleme` : 'Surse OK'}
            </span>
            <RunButton running={runs.data?.running} />
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-4 py-6">
        <Outlet />
      </main>
    </div>
  )
}
