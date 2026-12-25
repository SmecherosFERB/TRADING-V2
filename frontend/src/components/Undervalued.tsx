import { useMemo, useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { Check, ChevronDown, CircleHelp, X } from 'lucide-react'
import { getUndervalued, getValuation } from '../lib/api'
import type { CompanyValue, Undervalued as Data, ValueRegion } from '../lib/types'
import { fmtDate, fmtPrice } from '../lib/format'
import { Fold } from './Fold'
import { Card, CardHeader, EmptyState, Segmented, Skeleton, ToggleChip, buttonClass, focusRing } from './ui'

const pct = (x: number, digits = 1) => `${x >= 0 ? '+' : '−'}${Math.abs(x * 100).toFixed(digits)}%`
const plain = (x: number, digits = 1) => `${(x * 100).toFixed(digits)}%`
const tone = (x: number) => (x >= 0 ? 'text-emerald-300' : 'text-rose-300')
/** What $100 of the company brings in a year. */
const per100 = (x: number | null) => (x == null ? '–' : `${x < 0 ? '−' : ''}$${Math.abs(x * 100).toFixed(2)}`)
const worth = (x: number) => (x >= 1e12 ? `$${(x / 1e12).toFixed(1)} trillion` : x < 1e9 ? `$${Math.round(x / 1e6)} million` : `$${(x / 1e9).toFixed(x < 1e10 ? 1 : 0)} billion`)
const SIGN: Record<string, string> = { USD: '$', EUR: '€', GBP: '£' }
/** A share price in the money of its exchange; London counts in pence. */
const priced = (x: number, currency: string) => (SIGN[currency] ? `${SIGN[currency]}${fmtPrice(x)}` : `${fmtPrice(x)}${currency === 'GBX' ? 'p' : ` ${currency}`}`)
const OF = { us: 'US', europe: 'European' }
const month = (m: string) => new Date(`${m}-15T12:00:00`).toLocaleDateString('en-US', { month: 'long', year: 'numeric' })
const isFinance = (r: CompanyValue) => r.sector === 'Finance'

/** Far from its peers' price the exact number means nothing any more. */
function peerGap(r: CompanyValue): string {
  if (r.peer_price == null) return '–'
  const gap = r.peer_price / r.price - 1
  return gap > 1 ? 'over 2 times' : pct(gap, 0)
}

function Checks({ r, names }: { r: CompanyValue; names: Record<string, string> }) {
  const asked = Object.entries(r.checks).filter(([, v]) => v !== null)
  return (
    <ul className="space-y-1.5 text-sm text-zinc-300">
      {asked.map(([k, v]) => {
        const Icon = v === true ? Check : v === false ? X : CircleHelp
        return (
          <li key={k} className="flex gap-2">
            <Icon aria-label={v === true ? 'Yes' : v === false ? 'No' : 'Not known'} className={clsx('mt-0.5 size-4 shrink-0', v === true ? 'text-emerald-400' : v === false ? 'text-rose-400' : 'text-zinc-500')} />
            {names[k]}{v === 'unknown' && <span className="text-zinc-500"> (no figure)</span>}
          </li>
        )
      })}
    </ul>
  )
}

/** The three figures a price is judged by, in dollars. */
function Dollars({ r }: { r: CompanyValue }) {
  const lines: [string, number | null][] = isFinance(r)
    ? [['of profit a year', r.profit_yield], ['of its own capital (book value)', r.book_yield]]
    : [['of profit a year', r.profit_yield], ['of cash left over a year', r.cash_yield], ['of operating profit a year, its debts counted in the price', r.operating_yield]]
  return (
    <div className="text-sm text-zinc-300">
      <p>Every $100 you pay for it buys:</p>
      <ul className="mt-1 space-y-0.5">{lines.map(([what, x]) => <li key={what}><b className={clsx('num font-semibold', x != null && x < 0 ? 'text-rose-300' : 'text-zinc-100')}>{per100(x)}</b> {what}</li>)}</ul>
    </div>
  )
}

function Peers({ r }: { r: CompanyValue }) {
  if (r.peer_price == null) return null
  const gap = r.peer_price / r.price - 1
  return (
    <p className="text-sm text-zinc-300">
      Priced like the middle company of its kind ({r.peers}) it would cost {gap > 1 ? <b className="text-zinc-100">more than double</b> : <><b className="num text-zinc-100">{priced(r.peer_price, r.currency)}</b> ({pct(gap, 0)})</>}.
      <span className="text-zinc-500"> A comparison, not a forecast: the market often has a reason for the difference.</span>
    </p>
  )
}

function Notes({ r }: { r: CompanyValue }) {
  if (!r.notes.length) return null
  return <ul className="list-disc space-y-1 pl-4 text-sm text-amber-300 marker:text-amber-400/60">{r.notes.map((n) => <li key={n}>{n}</li>)}</ul>
}

function Row({ r, names, ranked, place }: { r: CompanyValue; names: Record<string, string>; ranked: boolean; place: boolean }) {
  const [open, setOpen] = useState(false)
  const failed = Object.values(r.checks).filter((v) => v === false || v === 'unknown').length
  return (
    <li>
      <button type="button" aria-expanded={open} onClick={() => setOpen((o) => !o)}
        className={clsx('grid w-full grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1 px-4 py-3 text-left transition hover:bg-zinc-800/30 sm:grid-cols-[minmax(0,1fr)_6rem_6rem_7rem_4.5rem_1rem]', focusRing)}>
        <span className="min-w-0">
          <span className="flex items-baseline gap-2">
            {ranked && <span className="num w-5 shrink-0 text-xs text-zinc-500">{r.listed}</span>}
            <span className="font-semibold text-zinc-100">{r.symbol}</span><span className="truncate text-sm text-zinc-300">{r.name}</span>
          </span>
          <span className={clsx('block truncate text-xs text-zinc-500', ranked && 'pl-7')}>
            {!ranked && failed > 0 && <><span className="text-rose-300">{failed} {failed === 1 ? 'check' : 'checks'} not passed</span> · </>}{place && `${r.place}, `}{r.industry || r.sector}, {worth(r.worth)}
          </span>
        </span>
        <span className="num text-right text-sm font-medium text-zinc-100 sm:hidden">{per100(r.profit_yield)}<span className="block text-xs font-normal text-zinc-500">profit per $100</span></span>
        <span className="num hidden text-right text-sm text-zinc-100 sm:block">{per100(r.profit_yield)}</span>
        <span className="num hidden text-right text-sm text-zinc-300 sm:block">{isFinance(r) ? '–' : per100(r.cash_yield)}</span>
        <span className="num hidden text-right text-sm text-zinc-300 sm:block">{peerGap(r)}</span>
        <span className={clsx('num hidden text-right text-sm sm:block', r.year == null ? 'text-zinc-500' : tone(r.year))}>{r.year == null ? '–' : pct(r.year / 100, 0)}</span>
        <ChevronDown className={clsx('hidden size-4 text-zinc-500 transition-transform sm:block', open && 'rotate-180')} />
      </button>
      {open && (
        <div className="grid gap-4 border-t border-zinc-800/60 bg-zinc-950/30 px-4 py-4 md:grid-cols-2">
          <div className="space-y-3">
            <p className="text-sm text-zinc-300">{priced(r.price, r.currency)} a share, cheaper than <b className="num text-zinc-100">{Math.floor(r.cheap ?? 0)}%</b> of all companies.{r.rising && ' It is above its average of the last 200 days and up over the year: the market has started to agree.'}</p>
            <Dollars r={r} /><Peers r={r} />
            <Link to={`/look?symbol=${encodeURIComponent(r.symbol)}&market=stocks`} className={buttonClass('secondary', 'sm')}>Chart, risk and news of {r.symbol}</Link>
          </div>
          <div className="space-y-3"><Checks r={r} names={names} /><Notes r={r} /></div>
        </div>
      )}
    </li>
  )
}

function Tested({ t }: { t: Data['test'] }) {
  const rows = [...Object.entries(t.periods), ['Whole time', t.whole] as const]
  return (
    <div className="space-y-3 text-sm text-zinc-300">
      <p className="max-w-prose">A list like this can’t be tested on the past: free company figures from back then, with the companies that went bankrupt, don’t exist. Portfolios of cheap US stocks do, dead companies included. Yearly gain after costs:</p>
      <table className="w-full max-w-xl text-sm">
        <thead className="text-xs text-zinc-500"><tr><th className="py-1.5 text-left font-medium">Years</th><th className="px-2 py-1.5 text-right font-medium">Cheapest tenth</th><th className="px-2 py-1.5 text-right font-medium">Cheap and profitable</th><th className="px-2 py-1.5 text-right font-medium">Half cheap, half fastest risers</th><th className="py-1.5 pl-2 text-right font-medium">All US stocks</th></tr></thead>
        <tbody className="divide-y divide-zinc-800/60">{rows.map(([label, p]) => (
          <tr key={label}><td className="py-1.5 text-zinc-300">{label}</td>{(['cheap', 'profitable', 'strong_too', 'market'] as const).map((k) => (
            <td key={k} className={clsx('num py-1.5 text-right last:pl-2 [&:not(:last-child)]:px-2', p[k].year === Math.max(p.cheap.year, p.profitable.year, p.strong_too.year, p.market.year) ? 'font-semibold text-zinc-100' : 'text-zinc-400')}>{plain(p[k].year)}</td>))}</tr>))}</tbody>
      </table>
      <p className="max-w-prose">Cheap stocks ended ahead in {plain(t.ahead.cheap['10'], 0)} of all ten-year stretches, and their worst fall was {plain(-t.whole.cheap.worst, 0)} (all stocks {plain(-t.whole.market.worst, 0)}). Our rule asked for better results in every one of the three periods. All three ways failed it in the last one, so your plan buys none of them. Since {t.recent.from.slice(0, 4)} alone they were ahead again ({plain(t.recent.cheap.year)} a year against {plain(t.recent.market.year)}), which is too short to change that.</p>
      <p className="text-xs text-zinc-500">Source: {t.source}, to {t.to}.</p>
    </div>
  )
}

function TestedInEurope({ t }: { t: Data['test'] }) {
  const e = t.europe
  return (
    <div className="space-y-3 text-sm text-zinc-300">
      <p className="max-w-prose">What the large European companies cheapest for their book value made a year, in dollars and after costs, dead companies included:</p>
      <table className="w-full max-w-md text-sm">
        <thead className="text-xs text-zinc-500"><tr><th className="py-1.5 text-left font-medium">Years</th><th className="px-2 py-1.5 text-right font-medium">Cheap ones</th><th className="py-1.5 pl-2 text-right font-medium">All of Europe</th></tr></thead>
        <tbody className="divide-y divide-zinc-800/60">{[...Object.entries(e.periods), ['Whole time', e.whole] as const].map(([label, p]) => (
          <tr key={label}><td className="py-1.5 text-zinc-300">{label}</td>
            <td className={clsx('num px-2 py-1.5 text-right', p.cheap.year > p.market.year ? 'font-semibold text-zinc-100' : 'text-zinc-400')}>{plain(p.cheap.year)}</td>
            <td className={clsx('num py-1.5 pl-2 text-right', p.market.year > p.cheap.year ? 'font-semibold text-zinc-100' : 'text-zinc-400')}>{plain(p.market.year)}</td></tr>))}</tbody>
      </table>
      <p className="max-w-prose">They ended ahead in {plain(e.ahead, 0)} of all ten-year stretches, and their worst fall was {plain(-e.whole.cheap.worst, 0)} (all of Europe {plain(-e.whole.market.worst, 0)}). That fails our rule, so your plan buys none of them.</p>
      <p className="text-xs text-zinc-500">Source: {t.source}, to {e.to}. It covers 16 western markets: Romania, Poland, Hungary and Czechia are not among them.</p>
    </div>
  )
}

function Followed({ f }: { f: Data['followed'] }) {
  const [shown, setShown] = useState(f.lists[0]?.month)
  const list = f.lists.find((l) => l.month === shown) ?? f.lists[0]
  const before = list && f.lists[f.lists.indexOf(list) + 1]
  const fresh = before ? list.symbols.filter((s) => !before.symbols.some((b) => b.symbol === s.symbol)).map((s) => s.symbol) : []
  if (!f.lists.length) return <p className="max-w-prose text-sm text-zinc-300">The first list is written down with the next run of the US market. From then on you see here what each month’s list made, next to {f.beside === 'SPY' ? 'SPY' : `${f.beside}, a fund of all European stocks`}. No list is ever changed afterwards.</p>
  return (
    <div className="space-y-3 text-sm text-zinc-300">
      <table className="w-full max-w-xl text-sm">
        <thead className="text-xs text-zinc-500"><tr><th className="py-1.5 text-left font-medium">List of</th><th className="px-2 py-1.5 text-right font-medium">Its stocks since</th><th className="py-1.5 pl-2 text-right font-medium">{f.beside}</th></tr></thead>
        <tbody className="divide-y divide-zinc-800/60">{f.lists.map((l) => (
          <tr key={l.month}><td className="py-1.5"><button type="button" aria-pressed={l === list} onClick={() => setShown(l.month)} className={clsx('rounded underline-offset-4 hover:underline', focusRing, l === list && 'font-semibold text-zinc-100')}>{month(l.month)}</button><span className="block text-xs text-zinc-500">from {fmtDate(l.on)}</span></td>
            <td className={clsx('num px-2 py-1.5 text-right', l.made == null ? 'text-zinc-500' : tone(l.made))}>{l.made == null ? 'no prices yet' : pct(l.made)}</td>
            <td className="num py-1.5 pl-2 text-right text-zinc-300">{l.beside == null ? '–' : pct(l.beside)}</td></tr>))}</tbody>
      </table>
      <p className="text-xs text-zinc-500">{f.lists.length < f.judged_after ? `Too early to judge: it takes ${f.judged_after} monthly lists.` : `Ahead of ${f.beside} with ${f.ahead} of ${f.of} lists.`} In equal parts, {f.beside === 'SPY' ? '' : 'in dollars, '}dividends included, costs not.</p>
      <div>
        <h3 className="mb-2 text-xs font-medium text-zinc-400">The stocks of {month(list.month)}{fresh.length > 0 && `, new on it: ${fresh.join(', ')}`}</h3>
        <ul className="flex flex-wrap gap-1.5">{list.symbols.map((s) => (
          <li key={s.symbol} title={s.name} className="rounded-md border border-zinc-800 px-2 py-1 text-xs"><Link to={`/look?symbol=${encodeURIComponent(s.symbol)}&market=stocks`} className="font-medium text-zinc-200 hover:underline">{s.symbol}</Link>{s.made != null && <span className={clsx('num ml-1.5', tone(s.made))}>{pct(s.made)}</span>}</li>))}</ul>
      </div>
    </div>
  )
}

const REGION = 'tv2-find-region'
function savedRegion(): ValueRegion {
  try { return localStorage.getItem(REGION) === 'europe' ? 'europe' : 'us' } catch { return 'us' }
}

function Choice({ label, all, value, options, onChange }: { label: string; all: string; value: string; options: string[]; onChange: (v: string) => void }) {
  return (
    <label className="flex items-center gap-2 text-xs text-zinc-400">{label}
      <select value={value} onChange={(e) => onChange(e.target.value)} className="max-w-44 rounded-lg border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 text-sm text-zinc-100 outline-none focus:border-accent">
        <option value="">{all}</option>{options.map((o) => <option key={o}>{o}</option>)}
      </select>
    </label>
  )
}

const COLS = ['Company', 'Profit per $100', 'Cash per $100', 'At its peers’ price', '1 year'] as const

/** Cheap companies that are not broken, with what the past says about buying them. */
export function Undervalued() {
  const [region, setRegion] = useState<ValueRegion>(savedRegion)
  const [place, setPlace] = useState('')
  const [view, setView] = useState<'list' | 'all'>('list')
  const [sector, setSector] = useState('')
  const [rising, setRising] = useState(false)
  const [more, setMore] = useState(40)
  const q = useQuery({ queryKey: ['undervalued', region, place], queryFn: () => getUndervalued(region, place), placeholderData: (old) => (old?.region === region ? old : undefined), staleTime: 600_000, retry: 1 })
  const d = q.data
  const listed = useMemo(() => d?.rows.filter((r) => r.listed != null) ?? [], [d])
  const all = useMemo(() => [...(d?.rows ?? [])].sort((a, b) => (b.cheap ?? 0) - (a.cheap ?? 0)), [d])
  const sectors = useMemo(() => [...new Set(all.map((r) => r.sector))].sort(), [all])
  const goTo = (r: ValueRegion) => {
    setRegion(r); setPlace(''); setSector(''); setMore(40)
    try { localStorage.setItem(REGION, r) } catch { /* private window */ }
  }
  const where = <Segmented value={region} onChange={goTo} options={[{ value: 'us', label: 'US' }, { value: 'europe', label: 'Europe' }]} />
  if (q.isPending) return <Card><CardHeader title="Undervalued stocks" right={where} /><Skeleton className="m-4 h-96" /></Card>
  if (q.isError) return <Card><CardHeader title="Undervalued stocks" right={where} /><EmptyState title="The company figures could not be loaded">{(q.error as Error).message}</EmptyState></Card>
  const t = q.data.test, last = Object.values(region === 'us' ? t.periods : t.europe.periods).at(-1)!
  const chosen = (view === 'list' ? listed : all.filter((r) => (!sector || r.sector === sector) && (!place || r.place === place))).filter((r) => !rising || r.rising)
  const note = (label: string): ReactNode => <span key={label} className={label === 'Company' ? '' : 'text-right'}>{label}</span>
  return (
    <Card>
      <CardHeader title="Undervalued stocks" sub={`${q.data.compared.toLocaleString('en-US')} ${OF[region]} companies compared, figures of ${fmtDate(q.data.as_of.slice(0, 10))}.`} right={where} />
      <p role="note" className="border-b border-zinc-800/80 px-4 py-3 text-sm leading-relaxed text-zinc-300">
        <span className="font-semibold text-zinc-100">A place to start your own research, not a part of your plan.</span> {region === 'us'
          ? <>Cheap US stocks made {plain(t.whole.cheap.year)} a year since 1963 and all US stocks {plain(t.whole.market.year)}.</>
          : <>Cheap European stocks made {plain(t.europe.whole.cheap.year)} a year since 1990 and all of Europe {plain(t.europe.whole.market.year)}.</>} Since 2007 it was the other way round: {plain(last.cheap.year)} against {plain(last.market.year)}. Buy several or none: a single one can stay cheap for years.
      </p>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 pt-3">
        <Segmented value={view} onChange={(v) => { setView(v); if (v === 'list') setPlace('') }} options={[{ value: 'list', label: 'Cheap and sound' }, { value: 'all', label: 'All the cheapest' }]} />
        {region === 'europe' && <Choice label="Exchange in" all="All of Europe" value={place} options={q.data.places} onChange={(p) => { setPlace(p); setMore(40); if (p) setView('all') }} />}
        {view === 'all' && <Choice label="Sector" all="All" value={sector} options={sectors} onChange={(s) => { setSector(s); setMore(40) }} />}
        <ToggleChip pressed={rising} onClick={() => setRising((x) => !x)} dot="green">Only those already rising</ToggleChip>
      </div>
      {view === 'list'
        ? <p className="max-w-prose px-4 pt-3 text-xs text-zinc-500">The {listed.length} cheapest that pass every health check, at most five from a sector{region === 'europe' && ', worth $500 million or more'}. Cheap means a low price for the profit, the cash and the operating profit together. Tap one for its checks.</p>
        : <p className="max-w-prose px-4 pt-3 text-xs text-zinc-500">{chosen.length} companies, the cheapest first, broken ones too: what fails says so.{place && ' Cheap or not is judged against all of Europe.'}</p>}
      <div aria-hidden className="mt-2 hidden gap-x-4 border-b border-zinc-800/80 px-4 py-2 text-xs font-medium text-zinc-500 sm:grid sm:grid-cols-[minmax(0,1fr)_6rem_6rem_7rem_4.5rem_1rem]">{COLS.map(note)}<span /></div>
      {chosen.length ? <ul aria-label="Undervalued stocks" className="divide-y divide-zinc-800/60">{chosen.slice(0, view === 'list' ? undefined : more).map((r) => <Row key={`${view}${r.symbol}`} r={r} names={q.data.checks} ranked={view === 'list'} place={region === 'europe' && !place} />)}</ul>
        : <EmptyState title={rising ? 'None of them is rising now' : 'No company passes every check today'} />}
      {view === 'all' && chosen.length > more && <div className="border-t border-zinc-800/60 p-3 text-center"><button type="button" onClick={() => setMore((m) => m + 60)} className={buttonClass('secondary', 'sm')}>Show more</button></div>}
      <Fold title="Does buying cheap stocks work?" note={region === 'us' ? '1963 to today' : '1990 to today'}>{region === 'us' ? <Tested t={t} /> : <TestedInEurope t={t} />}</Fold>
      <Fold title="How the lists did" note={q.data.followed.lists.length ? `${q.data.followed.lists.length} so far` : 'starts with the next run'}><Followed key={region} f={q.data.followed} /></Fold>
    </Card>
  )
}

/** On the page of one stock: is its price low or high for what the company earns. Nothing for funds, coins and small companies. */
export function ValuationCard({ symbol }: { symbol: string }) {
  const q = useQuery({ queryKey: ['valuation', symbol], queryFn: () => getValuation(symbol), staleTime: 600_000, retry: false })
  const r = q.data
  if (!r) return null
  const c = r.cheap
  const word = c == null ? null : c >= 80 ? 'Cheap' : c >= 60 ? 'Rather cheap' : c > 40 ? 'About average' : c > 20 ? 'Rather expensive' : 'Expensive'
  return (
    <Card>
      <CardHeader title="Is it cheap?" sub={c == null ? 'Some of its figures are missing, so it has no rank.'
        : `${word}: cheaper than ${Math.floor(c)}% of ${r.compared.toLocaleString('en-US')} ${OF[r.region]} companies${r.cheap_in_sector != null ? `, and than ${Math.floor(r.cheap_in_sector)}% of its sector` : ''}.`} />
      <div className="space-y-3 px-4 py-3">
        <Dollars r={r} /><Peers r={r} /><Checks r={r} names={r.checks_named} /><Notes r={r} />
        <p className="text-xs text-zinc-500">{r.listed != null ? <>Number {r.listed} on the list of <Link to="/look" className="text-zinc-300 underline underline-offset-2">undervalued stocks</Link>. </> : null}Growing companies look expensive here and can still be worth it. Since 2007 cheap stocks earned less than the rest.</p>
      </div>
    </Card>
  )
}
