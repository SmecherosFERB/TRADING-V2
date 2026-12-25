import { Link, NavLink, useLocation, useOutlet } from 'react-router'
import { AnimatePresence, motion } from 'motion/react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import clsx from 'clsx'
import { useEffect, useRef, useState } from 'react'
import { Activity, BarChart3, Briefcase, FlaskConical, LayoutDashboard, Moon, Search, ShieldCheck, Sun, Zap } from 'lucide-react'
import { getHealth, getProEnabled, getRuns } from '../lib/api'
import { Freshness } from './Freshness'
import { RunButton } from './RunButton'
import { MarketTape } from './MarketTape'
import { buttonClass, focusRing, IconButton } from './ui'
import { setTheme, useTheme } from '../lib/theme'

const links = [
  { to: '/', label: 'Today', icon: LayoutDashboard },
  { to: '/positions', label: 'Positions', icon: Briefcase },
  { to: '/stats', label: 'Stats', icon: BarChart3 },
  { to: '/trial', label: 'Trial', icon: FlaskConical },
  { to: '/pro', label: 'Crypto Pro', icon: Zap },
  { to: '/admin', label: 'Admin', icon: ShieldCheck },
]

export function AppShell() {
  const runs = useQuery({
    queryKey: ['runs'], queryFn: getRuns, refetchOnWindowFocus: true,
    refetchInterval: (q) => (q.state.data && (q.state.data.running.stocks || q.state.data.running.crypto) ? 3000 : 30000),
  })
  const qc = useQueryClient()
  const finished = runs.data && Math.max(0, ...runs.data.runs.filter((r) => r.status === 'ok').map((r) => r.id))
  const seen = useRef<number | undefined>(undefined)
  useEffect(() => {                        // a run ended while this page was open: its signals, trades and prices are new
    if (finished === undefined) return
    if (seen.current !== undefined && finished !== seen.current) void qc.invalidateQueries({ predicate: (q) => q.queryKey[0] !== 'runs' })
    seen.current = finished
  }, [finished, qc])
  const health = useQuery({ queryKey: ['health'], queryFn: getHealth, staleTime: Infinity })
  // Admin → Connections can switch Crypto Pro off: no menu link, its app is not loaded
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
  const outlet = useOutlet()
  const theme = useTheme()
  const showProApp = proOn && onPro && !!urlBot && !['trades', 'stats'].includes(search.get('tab') ?? '')
  return (
    <div className="min-h-screen">
      {health.data?.demo && (
        <div className="bg-amber-500/15 py-1 text-center text-xs font-medium text-amber-300">DEMO DATA — fictional signals, for testing only</div>
      )}
      <header className="sticky top-0 z-10 border-b border-zinc-800/80 bg-zinc-950/80 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center gap-3 px-4 py-3 sm:gap-6">
          <Link to="/" aria-label="TRADING-V2, to Today" className={clsx('flex shrink-0 items-center gap-2 rounded-lg font-semibold tracking-tight text-zinc-100', focusRing)}>
            <span className="grid size-7 place-items-center rounded-lg bg-accent/15 ring-1 ring-accent/35">
              <Activity className="size-4 text-accent" />
            </span>
            <span className="max-[359px]:hidden">TRADING-V2</span>
          </Link>
          <nav aria-label="Primary" className="hidden min-w-0 gap-1 lg:flex">
            {nav.map((l) => (
              <NavLink key={l.to} to={l.to} end
                className={({ isActive }) => clsx('relative inline-flex items-center gap-2 whitespace-nowrap rounded-lg px-3 py-1.5 text-sm font-medium transition-colors',
                  focusRing, isActive ? 'text-zinc-50' : 'text-zinc-400 hover:text-zinc-200')}>
                {({ isActive }) => (<>
                  {isActive && <motion.span layoutId="nav-pill" className="absolute inset-0 rounded-lg bg-zinc-800/70 ring-1 ring-inset ring-zinc-700/70"
                    transition={{ type: 'spring', stiffness: 500, damping: 38 }}>
                    <span className="absolute inset-x-3 -bottom-px h-0.5 rounded-full bg-accent" />
                  </motion.span>}
                  <l.icon className="relative size-4" /><span className="relative">{l.label}</span>
                </>)}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex shrink-0 items-center gap-1 sm:gap-3">
            <span title={failing.length ? failing.map((s) => `${s.name}: ${s.last_error}`).join('\n') : 'All sources responding'}
              className={clsx('hidden items-center gap-1.5 whitespace-nowrap text-xs sm:flex lg:hidden xl:flex', failing.length ? 'text-amber-400' : 'text-zinc-500')}>
              <span className={clsx('size-2 rounded-full animate-pulse-dot', failing.length ? 'bg-amber-400 text-amber-400' : 'bg-emerald-500 text-emerald-500')} />
              {failing.length ? `${failing.length} ${failing.length === 1 ? 'source' : 'sources'} failing` : 'Sources OK'}
            </span>
            <Link to="/look" aria-label="Look up a stock or coin" title="Look up a stock or coin" className={buttonClass('ghost', 'sm', 'w-9 px-0! text-zinc-400')}><Search className="size-4" /></Link>
            <IconButton label={theme === 'light' ? 'Switch to dark mode' : 'Switch to light mode'}
              icon={theme === 'light' ? Moon : Sun} onClick={() => setTheme(theme === 'light' ? 'dark' : 'light')} />
            <RunButton running={runs.data?.running} />
          </div>
        </div>
      </header>
      <Freshness runs={runs.data?.runs} />
      <MarketTape />
      <main className="mx-auto max-w-7xl px-4 pb-28 pt-6 lg:pb-8">
        {/* pages cross-fade: the old one fades out quickly, the new one settles in */}
        <AnimatePresence mode="wait" initial={false}>
          <motion.div key={page} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4, transition: { duration: 0.12, ease: 'easeIn' } }}
            transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}>
            {outlet}
          </motion.div>
        </AnimatePresence>
        {proBot && proOn && (
          <iframe key={proBot} title="Crypto Pro app" src={`/crypto-pro/index.html?bot=${encodeURIComponent(proBot)}`}
            className={clsx('mt-4 h-[calc(100vh-14rem)] min-h-[600px] w-full rounded-[14px] border border-zinc-800 bg-black', !showProApp && 'hidden')} />
        )}
      </main>
      <nav aria-label="Primary mobile"
        className={clsx('fixed inset-x-0 bottom-0 z-20 grid border-t', nav.length === 6 ? 'grid-cols-6' : 'grid-cols-5',
          'border-zinc-800/80 bg-zinc-950/90 pb-[env(safe-area-inset-bottom)] backdrop-blur lg:hidden')}>
        {nav.map((l) => (
          <NavLink key={l.to} to={l.to} end
            className={({ isActive }) => clsx('flex flex-col items-center gap-1 whitespace-nowrap py-2.5 text-[11px] font-medium transition', focusRing,
              isActive ? 'text-accent' : 'text-zinc-400')}>
            {({ isActive }) => (<>
              <span className="relative grid h-7 w-12 place-items-center">
                {isActive && <motion.span layoutId="nav-pill-mobile" className="absolute inset-0 rounded-full bg-accent/15"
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
