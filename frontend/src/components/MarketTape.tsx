import { Link } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { getPortfolios, getPositions, getRegime, getSignals } from '../lib/api'
import { actionOf } from './ActionBadge'
import { scoreColor } from './ScoreRing'
import { MARKET_LABEL } from '../lib/labels'

type Item = { key: string; to?: string; label: string; tone: 'gain' | 'loss' | 'short' | 'muted'; parts: [string, string, string?] }

const TONE = { gain: 'text-emerald-300', loss: 'text-rose-300', short: 'text-violet-300', muted: 'text-zinc-400' }
const ACTION = { buy: 'Buy', buy_half: 'Buy ½', short: 'Short', short_half: 'Short ½' } as Record<string, string>

function useItems(): Item[] {
  const signals = useQuery({ queryKey: ['signals'], queryFn: () => getSignals() })
  const positions = useQuery({ queryKey: ['positions'], queryFn: getPositions })
  const regime = useQuery({ queryKey: ['regime'], queryFn: getRegime })
  const portfolios = useQuery({ queryKey: ['portfolios'], queryFn: getPortfolios })
  const items: Item[] = []
  for (const p of positions.data?.open ?? []) {
    for (const a of p.alerts.filter((x) => x.level === 'sell' && !x.dismissed)) {
      items.push({ key: `alert-${a.id}`, to: '/positions', tone: 'loss', label: `${p.symbol} ${a.text.split(' (')[0]}`,
        parts: [p.symbol, a.text.split(' (')[0]] })
    }
  }
  for (const s of signals.data ?? []) {
    const a = actionOf(s)
    if (!(a in ACTION)) continue
    items.push({ key: `sig-${s.id}`, to: `/signal/${s.id}`, tone: a.startsWith('short') ? 'short' : 'gain',
      label: `${s.symbol} ${ACTION[a]} ${Math.round(s.score)}`, parts: [s.symbol, ACTION[a], String(Math.round(s.score))] })
  }
  for (const m of ['stocks', 'crypto'] as const) {
    const r = regime.data?.[m]
    if (r) items.push({ key: `regime-${m}`, to: '/', tone: r.entries === 'yes' ? 'gain' : r.entries === 'no' ? 'loss' : 'muted',
      label: `${MARKET_LABEL[m]} ${r.zone} ${Math.round(r.score)}`, parts: [MARKET_LABEL[m], r.zone, String(Math.round(r.score))] })
  }
  const core = portfolios.data?.core
  for (const a of core?.enabled && core.available ? core.assets.filter((x) => x.symbol !== 'BIL') : []) {
    const up = a.weight_next > 0 ? '▲' : '▼'
    items.push({ key: `core-${a.symbol}`, to: '/', tone: a.held ? 'gain' : 'muted',
      label: `${a.symbol} core ${a.held ? 'held' : 'out'} ${up}`, parts: [a.symbol, a.held ? 'core held' : 'core out', up] })
  }
  const fast = portfolios.data?.crypto_trend
  for (const a of fast?.enabled && fast.available ? fast.assets : []) {
    items.push({ key: `fast-${a.symbol}`, to: '/', tone: a.held ? 'gain' : 'muted',
      label: `${a.symbol} fast trend ${a.held ? 'held' : 'cash'} ${a.return_now > 0 ? '▲' : '▼'}`,
      parts: [a.symbol, a.held ? 'fast trend held' : 'fast trend cash', a.return_now > 0 ? '▲' : '▼'] })
  }
  return items
}

function Entry({ it, hidden }: { it: Item; hidden?: boolean }) {
  const body = (
    <>
      <span className="font-semibold text-zinc-100">{it.parts[0]}</span>
      <span className={TONE[it.tone]}>{it.parts[1]}</span>
      {it.parts[2] && <span className="num" style={/^\d+$/.test(it.parts[2]) ? { color: scoreColor(Number(it.parts[2])) } : undefined}>{it.parts[2]}</span>}
    </>
  )
  const cls = 'inline-flex shrink-0 items-center gap-1.5 px-4 text-xs'
  return (
    <Link to={it.to ?? '/'} tabIndex={hidden ? -1 : undefined} aria-hidden={hidden || undefined} aria-label={hidden ? undefined : it.label}
      className={clsx(cls, 'rounded transition-colors hover:bg-zinc-800/70 focus-visible:outline-2 focus-visible:outline-accent')}>
      {body}
    </Link>
  )
}

/** An exchange-style ticker of what matters today: sells on your positions, BUY/SHORT signals, market state and the
 *  Core book. Pauses on hover or focus; still with reduced motion. */
export function MarketTape() {
  const items = useItems()
  if (!items.length) return null
  const seconds = Math.max(30, items.length * 6)
  return (
    <section aria-label="Market tape" className="tape relative overflow-hidden border-b border-zinc-800/80 bg-zinc-950/70">
      <div className="pointer-events-none absolute inset-y-0 left-0 z-10 w-10 bg-gradient-to-r from-zinc-950 to-transparent" />
      <div className="pointer-events-none absolute inset-y-0 right-0 z-10 w-10 bg-gradient-to-l from-zinc-950 to-transparent" />
      <div className="tape-track flex w-max animate-tape py-1.5 [--tape-duration:var(--d)] motion-reduce:w-auto motion-reduce:overflow-x-auto"
        style={{ ['--d' as string]: `${seconds}s` }}>
        <div className="flex">{items.map((it) => <Entry key={it.key} it={it} />)}</div>
        <div className="flex motion-reduce:hidden" aria-hidden>{items.map((it) => <Entry key={`${it.key}-copy`} it={it} hidden />)}</div>
      </div>
    </section>
  )
}
