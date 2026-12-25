import { useMemo, useRef, useState, type PointerEvent } from 'react'
import { useQuery } from '@tanstack/react-query'
import { motion } from 'motion/react'
import clsx from 'clsx'
import { getAccountEquity } from '../lib/api'
import type { AccountEquity } from '../lib/types'
import { fmtDate } from '../lib/format'
import { AnimatedNumber } from './motion'
import { Fold } from './Fold'
import { MoneyMoved } from './MoneyMoved'
import { OwnCurrency, inCurrency } from './OwnCurrency'
import { TradesByYear } from './TradesByYear'
import { Segmented, Skeleton } from './ui'

type Range = '1m' | '3m' | '1y' | 'all'
const RANGES: { value: Range; label: string }[] = [
  { value: '1m', label: '1M' }, { value: '3m', label: '3M' }, { value: '1y', label: '1Y' }, { value: 'all', label: 'All' },
]
const DAYS: Record<Range, number> = { '1m': 31, '3m': 92, '1y': 366, all: Infinity }

const money = (x: number, digits = 0) => `$${Math.abs(x).toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits })}`
const signedMoney = (x: number) => `${x > 0 ? '+' : x < 0 ? '−' : ''}${money(x)}`
const signedPct = (x: number) => `${x > 0 ? '+' : x < 0 ? '−' : ''}${Math.abs(x).toFixed(Math.abs(x) < 10 ? 2 : 1)}%`
const tone = (x: number) => (x > 0 ? 'text-emerald-400' : x < 0 ? 'text-rose-400' : 'text-zinc-400')

interface Point { d: string; v: number; spy?: number }

/** The points within the range (all of them when the range holds fewer than two). */
function inRange(points: Point[], range: Range): Point[] {
  if (range === 'all' || points.length < 2) return points
  const last = Date.parse(points[points.length - 1].d)
  const out = points.filter((p) => last - Date.parse(p.d) <= DAYS[range] * 86_400_000)
  return out.length >= 2 ? out : points
}

/** The deepest fall from a high, with money added or taken out left aside: a withdrawal is not a loss. */
export function worstDrop(points: Point[], paid: { on: string; amount: number }[]): number {
  let level = 1, top = 1, worst = 0
  for (let i = 1; i < points.length; i++) {
    const flow = paid.filter((m) => m.on > points[i - 1].d && m.on <= points[i].d).reduce((a, m) => a + m.amount, 0)
    if (points[i - 1].v > 0) level *= (points[i].v - flow) / points[i - 1].v
    top = Math.max(top, level)
    worst = Math.min(worst, level / top - 1)
  }
  return worst * 100
}

const W = 1000, H = 180, PAD = 14

function Curve({ points, capital, paid }: { points: Point[]; capital: number; paid: { on: string; amount: number }[] }) {
  const box = useRef<HTMLDivElement>(null)
  const [hover, setHover] = useState<number | null>(null)
  const geo = useMemo(() => {
    const vs = points.flatMap((p) => (p.spy == null ? [p.v] : [p.v, p.spy]))
    let lo = Math.min(...vs, capital), hi = Math.max(...vs, capital)
    if (hi - lo < 1e-9) { lo -= 1; hi += 1 }
    const span = hi - lo
    const x = (i: number) => (points.length === 1 ? W / 2 : (i / (points.length - 1)) * W)
    const y = (v: number) => PAD + (1 - (v - lo) / span) * (H - 2 * PAD)
    const path = (value: (p: Point) => number) => points.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(value(p)).toFixed(1)}`).join(' ')
    const line = path((p) => p.v)
    const spy = points.every((p) => p.spy != null) ? path((p) => p.spy!) : null
    return { x, y, line, spy, area: `${line} L${W},${H} L0,${H} Z`, base: y(capital) }
  }, [points, capital])

  const onMove = (e: PointerEvent) => {
    const r = box.current?.getBoundingClientRect()
    if (!r || !r.width) return
    const f = Math.min(1, Math.max(0, (e.clientX - r.left) / r.width))
    setHover(Math.round(f * (points.length - 1)))
  }
  const h = hover != null ? points[hover] : null
  const first = points[0], last = points[points.length - 1]
  // money added or taken out: the step it makes in the curve is not a gain, so the curve says what it is
  const steps = [...paid.filter((m) => m.on > first.d && m.on <= last.d).reduce((a, m) => {
    const i = points.findIndex((p) => p.d >= m.on)
    return a.set(i, (a.get(i) ?? 0) + m.amount)
  }, new Map<number, number>())]
  return (
    <div ref={box} className="relative h-44 touch-none select-none sm:h-48" onPointerMove={onMove} onPointerLeave={() => setHover(null)}>
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className="absolute inset-0 size-full overflow-visible"
        role="img" aria-label={`Account value from ${money(first.v)} on ${fmtDate(first.d)} to ${money(last.v)} on ${fmtDate(last.d)}`}>
        <defs>
          <linearGradient id="hero-fill" x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor="var(--color-accent)" stopOpacity="0.22" />
            <stop offset="100%" stopColor="var(--color-accent)" stopOpacity="0" />
          </linearGradient>
        </defs>
        <line x1="0" x2={W} y1={geo.base} y2={geo.base} stroke="var(--color-zinc-700)" strokeDasharray="3 5"
          vectorEffect="non-scaling-stroke" />
        <motion.path d={geo.area} fill="url(#hero-fill)" initial={{ opacity: 0 }} animate={{ opacity: 1 }}
          transition={{ duration: 0.8, delay: 0.5 }} />
        {geo.spy && <path d={geo.spy} fill="none" stroke="var(--color-zinc-500)" strokeWidth="1.5" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />}
        <motion.path d={geo.line} fill="none" stroke="var(--color-accent)" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round"
          vectorEffect="non-scaling-stroke" initial={{ pathLength: 0 }} animate={{ pathLength: 1 }}
          transition={{ duration: 1.1, ease: [0.22, 1, 0.36, 1] }} />
        {steps.map(([i]) => <line key={i} x1={geo.x(i)} x2={geo.x(i)} y1="0" y2={H} stroke="var(--color-zinc-700)" strokeDasharray="2 4" vectorEffect="non-scaling-stroke" />)}
        {h && <line x1={geo.x(hover!)} x2={geo.x(hover!)} y1="0" y2={H} stroke="var(--color-zinc-600)" vectorEffect="non-scaling-stroke" />}
      </svg>
      {steps.length <= 4 && steps.map(([i, amount]) => (
        <span key={i} className={clsx('num pointer-events-none absolute bottom-0 whitespace-nowrap text-[11px] text-zinc-400', i > points.length / 2 ? '-translate-x-[calc(100%+5px)]' : 'translate-x-[5px]')}
          style={{ left: `${(geo.x(i) / W) * 100}%` }}>{money(amount)} {amount > 0 ? 'added' : 'taken out'}</span>
      ))}
      {h && (
        <>
          <span className="pointer-events-none absolute size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-accent ring-4 ring-accent/20"
            style={{ left: `${(geo.x(hover!) / W) * 100}%`, top: `${(geo.y(h.v) / H) * 100}%` }} />
          <div className={clsx('pointer-events-none absolute top-0 rounded-lg border border-zinc-800 bg-zinc-900/95 px-2.5 py-1.5 text-xs shadow-lg',
            hover! > points.length / 2 ? '-translate-x-[calc(100%+10px)]' : 'translate-x-2.5')}
            style={{ left: `${(geo.x(hover!) / W) * 100}%` }}>
            <div className="text-zinc-400">{fmtDate(h.d)}</div>
            <div className="num font-medium text-zinc-50">{money(h.v)}</div>
            {h.spy != null && <div className="num text-zinc-400">SPY {money(h.spy)}</div>}
          </div>
        </>
      )}
      <span className="pointer-events-none absolute right-0 text-[11px] text-zinc-500" style={{ top: `calc(${(geo.base / H) * 100}% + 4px)` }}>
        start {money(capital)}
      </span>
    </div>
  )
}

function Cell({ label, children, hint }: { label: string; children: React.ReactNode; hint?: React.ReactNode }) {
  return (
    <div className="min-w-0 px-4 py-3 sm:px-5">
      <div className="text-xs text-zinc-400">{label}</div>
      <div className="num mt-1 text-base font-medium text-zinc-100">{children}</div>
      {hint && <div className="mt-0.5 truncate text-xs text-zinc-500">{hint}</div>}
    </div>
  )
}

/** Where the value comes from, and which position moved it: the answer to "why is it up or down?". */
function WhatMoved({ d }: { d: AccountEquity }) {
  const rows = d.contributions ?? []
  return (
    <Fold title="What moved it" note={`${rows.length} ${rows.length === 1 ? 'position' : 'positions'}`}>
      <p aria-label="How the value is made" className="num flex flex-wrap items-baseline gap-x-2 gap-y-1 rounded-lg bg-zinc-950/50 px-3 py-2.5 text-sm text-zinc-400">
        <span className="font-medium text-zinc-50">{money(d.value)}</span>=
        <span>{d.added ? 'money put in' : 'starting capital'} <span className="text-zinc-200">{money(d.capital)}</span></span>+
        <span>profit from what you sold <span className={tone(d.realized_pnl)}>{signedMoney(d.realized_pnl)}</span></span>+
        <span>open profit at the last close <span className={tone(d.open_pnl)}>{signedMoney(d.open_pnl)}</span></span>
      </p>
      {d.after_tax_value != null && (
        <p className="num mt-2 text-xs text-zinc-400">After tax on the realised profit ({d.tax ? `stocks ${d.tax.stocks_pct}%, crypto ${d.tax.crypto_pct}%` : `${d.tax_pct}%`}, your settings{d.tax ? `: ${money(d.tax.amount)}` : ''}): about <span className="text-zinc-200">{money(d.after_tax_value)}</span>. An estimate, not tax advice.</p>
      )}
      <table className="mt-3 w-full text-sm">
        <caption className="sr-only">What each position added</caption>
        <thead><tr className="text-left text-xs text-zinc-500">
          <th className="py-1.5 font-medium">Position</th><th className="py-1.5 font-medium">Status</th>
          <th className="py-1.5 text-right font-medium">Last day</th><th className="py-1.5 text-right font-medium">Since bought</th>
        </tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id} className="border-t border-zinc-800/60">
              <td className="py-2 font-medium text-zinc-100">{r.portfolio ? <>{r.symbol} <span className="font-normal text-zinc-500">{r.portfolio}</span></>
                : <a href={`#position-${r.id}`} className="hover:underline">{r.symbol}</a>}</td>
              <td className="py-2 text-zinc-400">{r.status === 'open' ? 'Holding' : 'Sold'}</td>
              <td className={clsx('num py-2 text-right', tone(r.day_change))}>{r.status === 'open' || r.day_change ? signedMoney(r.day_change) : '—'}</td>
              <td className={clsx('num py-2 text-right', tone(r.total))}>{signedMoney(r.total)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-2 text-xs text-zinc-500">
        “Last day” is the change since the previous price day: the biggest movers are on top. Prices are the last stored
        closes, so the value moves after each daily run; sold positions stay counted at their sale price.
      </p>
    </Fold>
  )
}

/** The honest yardstick: what the same money, on the same days, would be worth in the fund anyone can buy. */
function NextToSpy({ d }: { d: AccountEquity }) {
  const gap = d.value - d.spy!.value
  const days = (Date.parse(d.points[d.points.length - 1].d) - Date.parse(d.points[0].d)) / 86_400_000
  return (
    <p className="num mt-2 max-w-prose text-sm text-zinc-400">
      <span aria-hidden className="mr-2 inline-block h-0.5 w-4 rounded bg-zinc-500 align-middle" />
      The same money in SPY would be <span className="text-zinc-200">{money(d.spy!.value)}</span> ({signedPct(d.spy!.return_pct)}):{' '}
      {Math.abs(gap) < 0.5 ? 'the same as yours.' : <>you have <span className={tone(gap)}>{money(gap)} {gap > 0 ? 'more' : 'less'}</span>.</>}
      {days < 365 && ' Less than a year says little: the plan holds less stock than SPY, so it falls behind when stocks rise and loses less when they fall.'}
    </p>
  )
}

/** The rules or you: how much of the result comes from placing other trades, on other days or at other prices than the plan. */
function NextToPlan({ d }: { d: AccountEquity }) {
  const gap = d.value - d.plan!.value
  const years = (Date.parse(d.points[d.points.length - 1].d) - Date.parse(d.points[0].d)) / 31_557_600_000
  return (
    <p className="num mt-1.5 max-w-prose text-sm text-zinc-400">
      Following the plan to the letter: <span className="text-zinc-200">{money(d.plan!.value)}</span> ({signedPct(d.plan!.return_pct)}).{' '}
      {Math.abs(gap) < d.value * (0.0025 + 0.01 * years) ? 'You are as good as level with it.'
        : <>You have <span className={tone(gap)}>{money(gap)} {gap > 0 ? 'more' : 'less'}</span>, from trades left out, placed late or at other prices, and from anything else you bought.</>}
    </p>
  )
}

export function AccountHero() {
  const q = useQuery({ queryKey: ['positions', 'equity'], queryFn: getAccountEquity })
  const [range, setRange] = useState<Range>('3m')
  const d = q.data
  const pts = useMemo(() => (d ? inRange(d.points.map((p, i) => ({ ...p, spy: d.spy?.points[i] })), range) : []), [d, range])
  if (!d) {
    return (
      <section className="surface-hero p-5 sm:p-7" aria-busy={q.isLoading}>
        <Skeleton className="h-4 w-28" /><Skeleton className="mt-3 h-12 w-64" /><Skeleton className="mt-6 h-40" />
      </section>
    )
  }
  const has = d.points.length > 0
  // money added or taken out inside the range is not a gain or a loss
  const moved = (d.money ?? []).filter((m) => pts.length && m.on > pts[0].d && m.on <= pts[pts.length - 1].d).reduce((a, m) => a + m.amount, 0)
  const signals = (d.contributions ?? []).some((c) => c.status === 'open' && !c.portfolio)   // only these have a stop
  const rangeChange = pts.length > 1 ? pts[pts.length - 1].v - pts[0].v - moved : 0
  return (
    <section aria-labelledby="hero-title" className="surface-hero overflow-hidden">
      <div className="flex flex-wrap items-start justify-between gap-4 px-5 pt-5 sm:px-7 sm:pt-7">
        <div className="min-w-0">
          <h2 id="hero-title" className="text-sm text-zinc-400">Account value</h2>
          <div className="mt-1 flex flex-wrap items-baseline gap-x-4 gap-y-1">
            <AnimatedNumber value={d.value} format={(v) => money(v)} duration={1.1}
              className="num text-5xl font-light tracking-tight text-zinc-50 sm:text-6xl" />
            {d.own && <span className="num text-sm text-zinc-400">{inCurrency(d.own.value, d.own.currency)}</span>}
            {has && (
              <span className={clsx('num text-sm font-medium', tone(d.change_day))}>
                <AnimatedNumber value={d.change_day} format={signedMoney} /> ({signedPct(d.change_day_pct)}) <span className="font-normal text-zinc-400">last day</span>
              </span>
            )}
          </div>
        </div>
        {has && d.points.length > 1 && <Segmented value={range} onChange={setRange} options={RANGES} />}
      </div>
      <div className="px-5 pt-4 sm:px-7">
        {has && pts.length > 1 ? (
          <>
            <Curve key={range} points={pts} capital={d.start ?? d.capital} paid={d.money ?? []} />
            <p className="num mt-1 text-xs text-zinc-500">
              {fmtDate(pts[0].d)} to {fmtDate(pts[pts.length - 1].d)}: <span className={tone(rangeChange)}>{signedMoney(rangeChange)}</span>
            </p>
            {d.spy && <NextToSpy d={d} />}
            {d.plan && <NextToPlan d={d} />}
          </>
        ) : (
          <p className="max-w-prose pb-2 text-sm text-zinc-400">
            {has ? 'Your curve appears after the next day’s prices.' : 'This is your starting capital. The curve starts when you confirm your first trades on the Today page.'}
          </p>
        )}
      </div>
      <div className="mt-4 grid grid-cols-2 divide-zinc-800/80 border-t border-zinc-800/80 sm:grid-cols-4 sm:divide-x">
        <Cell label="Open profit" hint={`${d.positions_open} ${d.positions_open === 1 ? 'position' : 'positions'} open`}>
          <span className={tone(d.open_pnl)}><AnimatedNumber value={d.open_pnl} format={signedMoney} /></span>
        </Cell>
        <Cell label="Realised" hint="from what you sold">
          <span className={tone(d.realized_pnl)}><AnimatedNumber value={d.realized_pnl} format={signedMoney} /></span>
        </Cell>
        <Cell label="Since start" hint={d.since ? `since ${fmtDate(d.since)}` : 'no positions yet'}>
          <span className={tone(d.total_pnl)}>{signedPct(d.total_pct)}</span>
        </Cell>
        {signals || d.open_risk_pct > 0 ? (
          <Cell label="Open risk" hint="lost if every stop is hit">
            {d.open_risk_pct.toFixed(1)}% <span className="text-sm font-normal text-zinc-500">of capital</span>
          </Cell>
        ) : (
          <Cell label="Worst drop" hint="from its highest day">{signedPct(worstDrop(d.points, d.money ?? []))}</Cell>
        )}
      </div>
      {has && <WhatMoved d={d} />}
      {has && <MoneyMoved rows={d.money ?? []} />}
      {has && <TradesByYear />}
      <OwnCurrency d={d} />
    </section>
  )
}
