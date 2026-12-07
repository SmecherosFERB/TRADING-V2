import { NavLink, Outlet, useLocation } from 'react-router'
import { motion } from 'motion/react'
import { useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { useState } from 'react'
import { Activity, BarChart3, Briefcase, LayoutDashboard, ShieldCheck, Zap } from 'lucide-react'
import { getHealth, getProEnabled, getRuns } from '../lib/api'
import { RunButton } from './RunButton'
import { MarketTape } from './MarketTape'
import { focusRing } from './ui'

const links = [
  { to: '/', label: 'Today', icon: LayoutDashboard },
  { to: '/positions', label: 'Positions', icon: Briefcase },
  { to: '/stats', label: 'Stats', icon: BarChart3 },
  { to: '/pro', label: 'Crypto Pro', icon: Zap },
  { to: '/admin', label: 'Admin', icon: ShieldCheck },
]

export function AppShell() {
  const runs = useQuery({
    queryKey: ['runs'], queryFn: getRuns,
    refetchInterval: (q) => (q.state.data && (q.state.data.running.stocks || q.state.data.running.crypto) ? 3000 : 30000),
  })
  const health = useQuery({ queryKey: ['health'], queryFn: getHealth, staleTime: Infinity })
  // Admin → Advanced settings can switch Crypto Pro off: no menu link, its app is not loaded
  const proOn = useQuery({ queryKey: ['pro-enabled'], queryFn: getProEnabled, refetchInterval: 60_000 }).data?.enabled !== false
  const nav = proOn ? links : links.filter((l) => l.to !== '/pro')
  const failing = runs.data?.sources.filter((s) => !s.ok) ?? []
  const location = useLocation()
  const page = '/' + (location.pathname.split('/')[1] ?? '')
  const onPro = page === '/pro'
  const search = new URLSearchParams(location.search)
  const urlBot = onPro ? search.get('bot') : null
  const [proBot, setProBot] = useState(urlBot)
  if (urlBot && urlBot !== proBot) setProBot(urlBot)  // the bot opened last keeps running on other pages
  const showProApp = proOn && onPro && !!urlBot && !['trades', 'stats'].includes(search.get('tab') ?? '')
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
            {nav.map((l) => (
              <NavLink key={l.to} to={l.to} end
                className={({ isActive }) => clsx('relative inline-flex items-center gap-2 rounded-lg px-3 py-1.5 text-sm font-medium transition-colors',
                  focusRing, isActive ? 'text-white' : 'text-zinc-400 hover:text-zinc-200')}>
                {({ isActive }) => (<>
                  {isActive && <motion.span layoutId="nav-pill" className="absolute inset-0 rounded-lg bg-zinc-800/90 ring-1 ring-zinc-700"
                    transition={{ type: 'spring', stiffness: 500, damping: 38 }} />}
                  <l.icon className="relative size-4" /><span className="relative">{l.label}</span>
                </>)}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex shrink-0 items-center gap-3">
            <span title={failing.length ? failing.map((s) => `${s.name}: ${s.last_error}`).join('\n') : 'All sources responding'}
              className={clsx('hidden items-center gap-1.5 text-xs sm:flex', failing.length ? 'text-amber-400' : 'text-zinc-500')}>
              <span className={clsx('size-2 rounded-full animate-pulse-dot', failing.length ? 'bg-amber-400 text-amber-400' : 'bg-emerald-500 text-emerald-500')} />
              {failing.length ? `${failing.length} ${failing.length === 1 ? 'source' : 'sources'} failing` : 'Sources OK'}
            </span>
            <RunButton running={runs.data?.running} />
          </div>
        </div>
      </header>
      <MarketTape />
      <main className="mx-auto max-w-7xl px-4 pb-28 pt-6 sm:pb-8">
        <motion.div key={page} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.25, ease: 'easeOut' }}>
          <Outlet />
        </motion.div>
        {proBot && proOn && (
          <iframe key={proBot} title="Crypto Pro app" src={`/crypto-pro/index.html?bot=${encodeURIComponent(proBot)}`}
            className={clsx('mt-4 h-[calc(100vh-14rem)] min-h-[600px] w-full rounded-2xl border border-zinc-800 bg-black', !showProApp && 'hidden')} />
        )}
      </main>
      <nav aria-label="Primary mobile"
        className={clsx('fixed inset-x-0 bottom-0 z-20 grid border-t', nav.length === 5 ? 'grid-cols-5' : 'grid-cols-4',
          'border-zinc-800/80 bg-zinc-950/90 pb-[env(safe-area-inset-bottom)] backdrop-blur sm:hidden')}>
        {nav.map((l) => (
          <NavLink key={l.to} to={l.to} end
            className={({ isActive }) => clsx('flex flex-col items-center gap-1 py-2.5 text-[11px] font-medium transition', focusRing,
              isActive ? 'text-emerald-300' : 'text-zinc-400')}>
            {({ isActive }) => (<>
              <span className="relative grid h-7 w-12 place-items-center">
                {isActive && <motion.span layoutId="nav-pill-mobile" className="absolute inset-0 rounded-full bg-emerald-500/15"
                  transition={{ type: 'spring', stiffness: 500, damping: 38 }} />}
                <l.icon className="relative size-5" />
              </span>
              {l.label}
            </>)}
          </NavLink>
        ))}
      </nav>
    </div>
  )
}
