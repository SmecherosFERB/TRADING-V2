import { useMemo, useState, type ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import clsx from 'clsx'
import { Eye, EyeOff } from 'lucide-react'
import { getLook, getPortfolioTrades, getSettings, putSettings } from '../lib/api'
import type { Look as LookData, Market } from '../lib/types'
import { fmtDate, fmtPrice } from '../lib/format'
import { ASSET_NAME, SETUP_LABEL } from '../lib/labels'
import { NewsFeed } from '../components/NewsFeed'
import { PriceChart, type Level } from '../components/PriceChart'
import { Undervalued, ValuationCard } from '../components/Undervalued'
import { SymbolSearch } from '../components/SymbolSearch'
import { useToast } from '../components/Toast'
import { Button, Card, CardHeader, EmptyState, Segmented, Skeleton, buttonClass } from '../components/ui'

const pct = (x: number, digits = 1) => `${x >= 0 ? '+' : '−'}${(Math.abs(x) * 100).toFixed(digits)}%`
const tone = (x: number) => (x >= 0 ? 'text-emerald-300' : 'text-rose-300')
const monthYear = (d: string) => new Date(`${d}T12:00:00`).toLocaleDateString('en-US', { month: 'short', year: 'numeric' })
const RECENT = 'tv2-looked-up'
type Seen = { symbol: string; market: Market }

function recent(): Seen[] {
  try { return (JSON.parse(localStorage.getItem(RECENT) ?? '[]') as Seen[]).filter((s) => s?.symbol && s.market).slice(0, 6) } catch { return [] }
}
function remember(s: Seen) {
  try { localStorage.setItem(RECENT, JSON.stringify([s, ...recent().filter((r) => r.symbol !== s.symbol || r.market !== s.market)].slice(0, 6))) } catch { /* private window */ }
}

const to = (s: Seen) => `/look?symbol=${encodeURIComponent(s.symbol)}&market=${s.market}`
const chip = 'shrink-0 whitespace-nowrap rounded-lg border border-zinc-800 bg-zinc-900/60 px-3 py-1.5 text-sm font-medium text-zinc-200 transition hover:border-zinc-600'

function Start() {
  const held = useQuery({ queryKey: ['portfolio-trades'], queryFn: getPortfolioTrades }).data?.holdings ?? []
  const mine = [...new Map(held.map((h) => [h.stands_for ?? h.symbol, { symbol: h.stands_for ?? h.symbol, market: (h.market === 'crypto' ? 'crypto' : 'stocks') as Market }])).values()]
  const groups: [string, Seen[]][] = [
    ['Looked up last', recent()],
    [mine.length ? 'What you hold' : 'What the app’s portfolios can hold', mine.length ? mine
      : [...['SPY', 'VNQ', 'EFA', 'GLD', 'TLT'].map((symbol) => ({ symbol, market: 'stocks' as const })), ...['BTC', 'ETH'].map((symbol) => ({ symbol, market: 'crypto' as const }))]],
  ]
  return (
    <Card className="space-y-5 p-4 sm:p-5">
      {groups.filter(([, list]) => list.length).map(([title, list]) => (
        <section key={title} aria-label={title}>
          <h2 className="mb-2 text-sm font-medium text-zinc-300">{title}</h2>
          <div className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 [scrollbar-width:none] sm:mx-0 sm:flex-wrap sm:overflow-visible sm:px-0 sm:pb-0">
            {list.map((s) => <Link key={`${s.market}${s.symbol}`} to={to(s)} className={chip}>{s.symbol}{ASSET_NAME[s.symbol] && <span className="ml-1.5 font-normal text-zinc-500">{ASSET_NAME[s.symbol]}</span>}</Link>)}
          </div>
        </section>
      ))}
    </Card>
  )
}

/** Added to the list the app scans every night, whatever its size. */
function Watch({ d }: { d: LookData }) {
  const qc = useQueryClient()
  const toast = useToast()
  const key = d.market === 'crypto' ? 'watchlist_crypto' : 'watchlist_stocks'
  const change = useMutation({
    mutationFn: async () => {
      const list = (await getSettings())[key]
      return putSettings({ [key]: d.app.watched ? list.filter((s) => s !== d.symbol) : [...list, d.symbol] })
    },
    onSuccess: () => {
      toast(d.app.watched ? `${d.symbol} is off your watchlist` : `${d.symbol} is on your watchlist: scanned from the next run on`)
      for (const k of ['look', 'settings']) void qc.invalidateQueries({ queryKey: [k] })
    },
    onError: (e) => toast((e as Error).message, 'error'),
  })
  if (!d.app.can_watch) return null
  const Icon = d.app.watched ? EyeOff : Eye
  return <Button size="sm" variant="secondary" onClick={() => change.mutate()} disabled={change.isPending}><Icon className="size-4" />{d.app.watched ? 'Stop watching' : 'Watch'}</Button>
}

function Trend({ d }: { d: LookData }) {
  const known = Object.values(d.returns).filter((r): r is number => r != null)
  const up = known.filter((r) => r > 0).length
  const gap = d.average_200 ? d.price / d.average_200 - 1 : null
  return (
    <Card>
      <CardHeader title="Trend" sub={known.length ? `${up} of ${known.length} trends up. The Core book counts the same ones for its own markets.` : 'Too new to have a trend.'} />
      <div className="grid grid-cols-4 divide-x divide-zinc-800/80">
        {(['1', '3', '6', '12'] as const).map((m) => (
          <div key={m} className="px-2 py-3 text-center">
            <div className="text-xs text-zinc-500">{m === '12' ? '1 year' : `${m} month${m === '1' ? '' : 's'}`}</div>
            <div className={clsx('num mt-1 text-sm font-semibold', d.returns[m] == null ? 'text-zinc-500' : tone(d.returns[m]))}>{d.returns[m] == null ? '—' : pct(d.returns[m])}</div>
          </div>
        ))}
      </div>
      {gap != null && <p className="border-t border-zinc-800/80 px-4 py-3 text-sm text-zinc-300">Now {(Math.abs(gap) * 100).toFixed(0)}% {gap >= 0 ? 'above' : 'below'} its average price of the last 200 days.</p>}
    </Card>
  )
}

function Risk({ d }: { d: LookData }) {
  const of1000 = (x: number) => `$${Math.round(Math.abs(x) * 1000)}`
  const wild = d.spy?.wild
  const w = d.worst_fall
  const alike = d.spy?.together
  return (
    <Card>
      <CardHeader title="What $1,000 in it feels like" />
      <ul className="space-y-2.5 px-4 py-3 text-sm text-zinc-300">
        <li>Four days in five it moves by less than <b className="num text-zinc-100">{of1000(d.day.usual)}</b>. Its worst day of the last year cost <b className="num text-zinc-100">{of1000(d.day.worst)}</b>.</li>
        <li>Its deepest fall since {monthYear(d.since)}: <b className="num text-rose-300">{pct(w.depth, 0)}</b>, from {monthYear(w.from)} to {monthYear(w.to)}
          {d.spy && <> (SPY’s was {pct(d.spy.worst_fall, 0)})</>}. {w.now < -0.005 ? `Today it is ${(-w.now * 100).toFixed(0)}% below its highest close.` : 'Today it is at its highest close.'}</li>
        {wild != null && <li>{wild >= 1.15 ? <>It swings <b className="num text-zinc-100">{wild.toFixed(1)}</b> times as much as SPY: <b className="num text-zinc-100">${Math.round(1000 / wild / 10) * 10}</b> in it moves your account like $1,000 in SPY.</>
          : wild <= 0.87 ? 'It swings less than SPY.' : 'It swings about as much as SPY.'}
          {alike != null && (alike > 0.7 ? ' It mostly rises and falls together with it.' : alike > 0.35 ? ' Its weeks are partly like SPY’s.' : ' Its weeks have little to do with SPY’s.')}</li>}
      </ul>
    </Card>
  )
}

function Grown({ d }: { d: LookData }) {
  const rows = (['1', '5', '10'] as const).flatMap((y) => (d.spy?.grown[y] ? [{ y, ...d.spy.grown[y] }] : []))
  if (!rows.length) return null
  const usd = (x: number) => `$${x.toLocaleString('en-US')}`
  return (
    <Card>
      <CardHeader title="$1,000 back then, today" sub={`${d.grown_in !== 'USD' ? `Counted in ${d.currency}; SPY in dollars. ` : d.currency !== 'USD' ? 'Both in dollars. ' : ''}Dividends included, costs and tax not.`} />
      <table className="w-full text-sm">
        <thead className="text-xs text-zinc-500"><tr><th className="px-4 py-1.5 text-left font-medium">Put in</th><th className="px-2 py-1.5 text-right font-medium">{d.symbol}</th><th className="px-4 py-1.5 text-right font-medium">SPY</th></tr></thead>
        <tbody className="divide-y divide-zinc-800/70">{rows.map((r) => (
          <tr key={r.y}><td className="px-4 py-2 text-zinc-300">{r.y === '1' ? 'a year ago' : `${r.y} years ago`}</td>
            <td className={clsx('num px-2 py-2 text-right', r.own >= r.spy ? 'font-semibold text-emerald-300' : 'text-zinc-200')}>{usd(r.own)}</td>
            <td className={clsx('num px-4 py-2 text-right', r.spy > r.own ? 'font-semibold text-emerald-300' : 'text-zinc-200')}>{usd(r.spy)}</td></tr>))}
        </tbody>
      </table>
      <p className="border-t border-zinc-800/80 px-4 py-3 text-xs text-zinc-500">The names one thinks of are often the ones that already rose; the rest are forgotten. A past rise says little about the next one.</p>
    </Card>
  )
}

function InTheApp({ d }: { d: LookData }) {
  const lines = [
    ...d.app.holds.map((h) => <>You hold it for the {h.portfolio}: <b className="num text-zinc-100">${Math.round(h.value).toLocaleString('en-US')}</b>. The weekly check says when to sell.</>),
    ...(d.app.position ? [<>You have an open position in it, on <Link to="/positions" className="text-accent hover:underline">Positions</Link>.</>] : []),
    ...(d.app.signal ? [<>The daily signals found a <Link to={`/signal/${d.app.signal.id}`} className="text-accent hover:underline">{SETUP_LABEL[d.app.signal.setup] ?? d.app.signal.setup}</Link> on {fmtDate(d.app.signal.signal_date)}. In our tests such signals did no better than random picks.</>] : []),
  ]
  if (!d.app.holds.length && d.app.can_hold.length) lines.push(<>The {d.app.can_hold.join(' and the ')} can hold it, and buys it on <Link to="/" className="text-accent hover:underline">Today</Link> when its trends are up.</>)
  if (!lines.length) lines.push(<>{d.app.scanned ? 'The app scans it every day and has no signal on it.' : 'The app does not follow it.'} The portfolios hold no single stocks and no small coins, because no way of picking them passed our tests.</>)
  return <Card className="order-1 space-y-2 px-4 py-3 text-sm text-zinc-300">{lines.map((l, i) => <p key={i}>{l}</p>)}</Card>
}

const RANGE = [{ value: '63', label: '3 months' }, { value: '252', label: '1 year' }, { value: '520', label: '2 years' }] as const

function Result({ d, news }: { d: LookData; news: ReactNode }) {
  const [days, setDays] = useState<(typeof RANGE)[number]['value']>('252')
  const n = Math.round(Number(days) * (d.market === 'crypto' && days !== '520' ? 365 / 252 : 1))
  const bars = useMemo(() => d.bars.slice(-n), [d.bars, n])
  const levels = useMemo<Level[]>(() => (d.average_200 ? [{ price: d.average_200, color: 'var(--color-zinc-400)', title: '200-day average', dashed: true }] : []), [d.average_200])
  const now = d.live?.price ?? d.price
  const change = d.live && Math.abs(d.live.price / d.price - 1) > 1e-6 ? d.live.price / d.price - 1 : d.change
  return (
    <>
      <div className="flex flex-wrap items-end gap-x-6 gap-y-3">
        <div className="min-w-0">
          <h2 className="text-2xl font-semibold tracking-tight text-zinc-50">{d.name ?? d.symbol} {d.name && <span className="text-base font-normal text-zinc-400">{d.symbol}</span>}</h2>
          <p className="mt-1 flex flex-wrap items-baseline gap-x-3">
            <span className="num text-3xl font-light text-zinc-50">{d.currency === 'USD' ? '$' : ''}{fmtPrice(now)}{d.currency !== 'USD' && <span className="ml-1.5 text-base text-zinc-400">{d.currency}</span>}</span>
            <span className={clsx('num text-sm font-medium', tone(change))}>{pct(change, 2)} <span className="font-normal text-zinc-400">{change === d.change ? `on ${fmtDate(d.on)}` : `since the close of ${fmtDate(d.on)}`}</span></span>
          </p>
        </div>
        <div className="ml-auto flex gap-2">
          <Watch d={d} />
          {d.app.signal && <Link to={`/signal/${d.app.signal.id}`} className={buttonClass('secondary', 'sm')}>Its signal</Link>}
        </div>
      </div>
      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-5 lg:grid-cols-[minmax(0,1fr)_380px]">
        <div className="contents lg:block lg:space-y-5">
          <Card className="p-2 sm:p-3">
            <div className="flex justify-end pb-2"><Segmented value={days} onChange={setDays} options={[...RANGE]} /></div>
            <PriceChart bars={bars} levels={levels} height={400} />
          </Card>
          <InTheApp d={d} />
          <div className="order-3">{news}</div>
        </div>
        <div className="order-2 space-y-5">{d.market === 'stocks' && <ValuationCard symbol={d.symbol} />}<Trend d={d} /><Risk d={d} /><Grown d={d} /></div>
      </div>
    </>
  )
}

/** Any stock, fund or coin: its price, trend and risk in plain words, and the news about it. */
export default function Look() {
  const [params, setParams] = useSearchParams()
  const symbol = (params.get('symbol') || '').toUpperCase()
  const market: Market = params.get('market') === 'crypto' ? 'crypto' : 'stocks'
  const q = useQuery({
    queryKey: ['look', market, symbol], enabled: Boolean(symbol), staleTime: 60_000, retry: false,
    queryFn: async () => { const d = await getLook(market, symbol); remember({ symbol, market }); return d },
  })
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-zinc-50">{symbol ? 'Look up' : 'Find'}</h1>
        <p className="mb-3 text-sm text-zinc-400">Any stock, fund or coin: its trend, its risk in dollars, and what is said about it.{!symbol && ' Below: companies whose price is low for what they earn.'} To inform you, not a signal to buy.</p>
        <SymbolSearch value={symbol} onPick={(s, m) => setParams({ symbol: s, market: m })} autoFocus={!symbol} />
      </div>
      {!symbol ? <><Start /><Undervalued /></> : (
        q.isPending ? <Skeleton className="h-96" /> : q.isError ? <Card><EmptyState title={`Nothing found for ${symbol}`}>{(q.error as Error).message}</EmptyState></Card>
          : <Result key={`${market}${symbol}`} d={q.data} news={<NewsFeed symbol={symbol} market={market} start={Number(params.get('hours'))} />} />
      )}
    </div>
  )
}
