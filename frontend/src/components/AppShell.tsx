import { NavLink, Outlet } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { Activity, BarChart3, Briefcase, LayoutDashboard, Newspaper, ShieldCheck, SlidersHorizontal } from 'lucide-react'
import { getHealth, getRuns } from '../lib/api'
import { RunButton } from './RunButton'
import { focusRing } from './ui'

const links = [
  { to: '/', label: 'Today', icon: LayoutDashboard },
  { to: '/positions', label: 'Positions', icon: Briefcase },
  { to: '/news', label: 'News', icon: Newspaper },
  { to: '/stats', label: 'Stats', icon: BarChart3 },
  { to: '/settings', label: 'Settings', icon: SlidersHorizontal },
  { to: '/admin', label: 'Admin', icon: ShieldCheck },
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
        <div className="bg-amber-500/15 py-1 text-center text-xs font-medium text-amber-300">DEMO DATA — fictional signals, for testing only</div>
      )}
      <header className="sticky top-0 z-10 border-b border-zinc-800/80 bg-zinc-950/80 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center gap-3 px-4 py-3 sm:gap-6">
          <div className="flex shrink-0 items-center gap-2 font-semibold tracking-tight text-zinc-100">
            <span className="grid size-7 place-items-center rounded-lg bg-emerald-500/15 ring-1 ring-emerald-500/30">
              <Activity className="size-4 text-emerald-400" />
            </span>
            <span>TRADING-V2</span>
          </div>
          <nav aria-label="Primary" className="hidden min-w-0 gap-1 sm:flex">
            {links.map((l) => (
              <NavLink key={l.to} to={l.to} end
                className={({ isActive }) => clsx('inline-flex items-center gap-2 rounded-lg px-3 py-1.5 text-sm font-medium transition',
                  focusRing, isActive ? 'bg-zinc-800/90 text-white ring-1 ring-zinc-700' : 'text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200')}>
                <l.icon className="size-4" />{l.label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex shrink-0 items-center gap-3">
            <span title={failing.length ? failing.map((s) => `${s.name}: ${s.last_error}`).join('\n') : 'All sources responding'}
              className={clsx('hidden items-center gap-1.5 text-xs sm:flex', failing.length ? 'text-amber-400' : 'text-zinc-500')}>
              <span className={clsx('size-2 rounded-full', failing.length ? 'bg-amber-400' : 'bg-emerald-500')} />
              {failing.length ? `${failing.length} ${failing.length === 1 ? 'source' : 'sources'} failing` : 'Sources OK'}
            </span>
            <RunButton running={runs.data?.running} />
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-4 pb-28 pt-6 sm:pb-8">
        <Outlet />
      </main>
      <nav aria-label="Primary mobile"
        className="fixed inset-x-0 bottom-0 z-20 grid grid-cols-6 border-t border-zinc-800/80 bg-zinc-950/90 pb-[env(safe-area-inset-bottom)] backdrop-blur sm:hidden">
        {links.map((l) => (
          <NavLink key={l.to} to={l.to} end
            className={({ isActive }) => clsx('flex flex-col items-center gap-1 py-2.5 text-[11px] font-medium transition', focusRing,
              isActive ? 'text-emerald-300' : 'text-zinc-400')}>
            {({ isActive }) => (<>
              <span className={clsx('grid h-7 w-12 place-items-center rounded-full transition', isActive && 'bg-emerald-500/15')}><l.icon className="size-5" /></span>
              {l.label}
            </>)}
          </NavLink>
        ))}
      </nav>
    </div>
  )
}
