import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import clsx from 'clsx'
import { Link } from 'react-router'
import { Check } from 'lucide-react'
import { getPortfolioTrades, placePortfolioTrades, putAdminSettings, undoPortfolioTrades } from '../lib/api'
import type { PortfolioOrder, TradingHours, YearlyFees } from '../lib/types'
import { fmtDate, fmtPrice, todayLocal } from '../lib/format'
import { ASSET_NAME } from '../lib/labels'
import { useToast } from './Toast'
import { Button, Card, CardHeader, Skeleton } from './ui'

const usd = (x: number | null) => (x == null ? '—' : `$${x.toLocaleString('en-US', { maximumFractionDigits: 0 })}`)
const units = (o: PortfolioOrder) => Number(o.qty.toFixed(o.market === 'crypto' ? 6 : 4))
const input = 'num w-20 sm:w-24 rounded-lg border border-zinc-700 bg-zinc-950 px-2 py-1 text-right text-sm text-zinc-100 outline-none focus:border-accent'
const id = (o: PortfolioOrder) => `${o.key}|${o.symbol}`

const pct = (x: number) => `${x < 0 ? '−' : '+'}${Math.abs(x * 100).toFixed(1)}%`

/** With a fee per order a plain mix that hardly trades was the better choice (rule and test: small_account_lab.py). Said plainly, with its price. */
function SimpleMix({ fees: f, placed }: { fees?: YearlyFees | null; placed?: boolean }) {
  const qc = useQueryClient(), toast = useToast()
  const use = useMutation({
    mutationFn: () => putAdminSettings({ 'strategies.core_book.rules': 'simple' }),
    onSuccess: () => { toast(`The Core book now follows the simple 60/40. ${placed ? 'Its trades come with the next weekly check' : 'This is its list'}`); void qc.invalidateQueries() },
    onError: (e: Error) => toast(e.message, 'error'),
  })
  if (!f?.mix?.length) return null
  const deeper = f.mix.every((m) => m.mix_drop < m.book_drop)
  return (
    <div role="note" className="mx-4 my-3 max-w-3xl rounded-lg border border-amber-500/30 bg-amber-500/5 px-3 py-2 text-sm text-zinc-200">
      <p><b className="font-semibold">With this fee, a plain 60/40 has been the better choice.</b> That is 60% in US stocks and 40% in medium US bonds, traded only when the split is 10 points off: about one order a year.</p>
      <table className="mt-2 w-full max-w-md text-xs" aria-label="The Core book next to a plain 60/40, after your fee">
        <thead className="text-left text-zinc-400"><tr><th className="py-1 font-medium">A year, after your fee (worst drop)</th><th className="pl-3 text-right font-medium">Core book</th><th className="pl-3 text-right font-medium">60/40</th></tr></thead>
        <tbody>{f.mix.map((m) => (
          <tr key={m.period}><td className="num py-0.5">{m.period}</td>
            <td className="num pl-3 text-right">{pct(m.book)} <span className="text-zinc-400">({pct(m.book_drop)})</span></td>
            <td className="num pl-3 text-right">{pct(m.mix)} <span className="text-zinc-400">({pct(m.mix_drop)})</span></td></tr>
        ))}</tbody>
      </table>
      <p className="mt-2 text-xs text-zinc-400">{deeper && 'Its price is the deeper drop. '}Coins are left out of both. What helps: a broker without a minimum fee, more money in the plan, or the simple mix itself. You can go back at any time in Admin.</p>
      <Button size="sm" variant="secondary" className="mt-2" disabled={use.isPending} onClick={() => use.mutate()}>Use the simple 60/40</Button>
    </div>
  )
}

/** Whether the broker's minimum fee eats the portfolio, and the setting that helps. */
function FeeLine({ fees: f }: { fees?: YearlyFees | null }) {
  const link = 'text-accent underline-offset-2 hover:underline'
  if (!f) {
    return <span className="mt-1 block">Does your broker charge a minimum per order? <Link to="/admin?tab=settings" className={link}>Enter it under Costs</Link>:
      with a small account it can cost more than the portfolio earns.</span>
  }
  if (f.simple) return <span className="mt-1 block">At ${f.per_order.toFixed(2)} an order, the simple 60/40 costs about ${f.usd.toFixed(2)} a year.</span>
  const much = (f.pct ?? 0) >= 0.5
  return (
    <span className={clsx('mt-1 block', much && 'text-amber-300')}>At ${f.per_order.toFixed(2)} an order, the Core book’s {f.orders} or so orders cost about {usd(f.usd)} a year, {f.pct}% of what it holds.
      {much && f.wide && <> With its <Link to="/admin?tab=strategies" className={link}>smallest change to trade</Link> at {f.wide.band_pct}% it would be {f.wide.orders} orders and {f.wide.pct}%.</>}</span>
  )
}

/** The first list asks for everything at once. Numbers from backend/scripts/start_lab.py (a test there keeps them right). */
function AllAtOnce() {
  return (
    <p className="mx-4 mt-3 max-w-3xl text-sm text-zinc-300">
      <b className="font-semibold text-zinc-100">Everything at once, or in parts?</b> In 463 starts since 1987, putting the whole sum in at once ended the first year ahead of
      six monthly parts in two cases of three, by $119 per $10,000 on average. Its worst first year was −18%, against −13% in parts. To go in parts, enter a
      sixth of your money as <Link to="/admin?tab=account" className="text-accent underline-offset-2 hover:underline">capital</Link> now and add the rest month by month under My positions.
    </p>
  )
}

const clock = (iso: string) => new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false })
const day = (iso: string) => new Date(iso).toLocaleDateString('en-US', { weekday: 'long', month: 'short', day: 'numeric' })

/** Holidays and short days differ between New York and London, so the next session is spelled out in the reader's own time. */
function Hours({ hours: h }: { hours?: TradingHours }) {
  if (!h) return null
  const today = new Date(h.opens_at).toDateString() === new Date().toDateString()
  return <b className="font-medium text-zinc-300">{h.open ? `${h.city} is open until ${clock(h.closes_at)} your time` : `${h.city} opens ${today ? 'today' : day(h.opens_at)}, ${clock(h.opens_at)}–${clock(h.closes_at)} your time`}{h.early && ' (a short day)'}. </b>
}

/** The next check is the very next close: orders placed now could be reversed a day later, and paid for twice. */
function CheckSoon({ next, orders }: { next?: Record<string, string>; orders: PortfolioOrder[] }) {
  const soon = Object.entries(next ?? {}).map(([key, day]) => ({ name: orders.find((o) => o.key === key)?.portfolio ?? key, day }))
  if (!soon.length) return null
  const all = orders.every((o) => next?.[o.key])
  return (
    <p role="note" className="mx-4 my-3 rounded-lg border border-amber-500/30 bg-amber-500/5 px-3 py-2 text-sm text-zinc-200">
      <b className="font-semibold">{all ? 'Better wait for the new list.' : `Better wait with the ${soon.map((x) => x.name).join(' and ')} trades.`}</b>{' '}
      {soon.map((x) => `The ${x.name} is checked again after the close on ${fmtDate(x.day)}`).join('; ')}. Placed now, some of these trades could change right after, and you would pay the costs twice.
    </p>
  )
}

/** The orders the portfolios ask for since their last check, at live prices; confirming them records what you really hold. */
export function TradesCard() {
  const q = useQuery({ queryKey: ['portfolio-trades'], queryFn: getPortfolioTrades, refetchInterval: 60_000 })
  const qc = useQueryClient()
  const toast = useToast()
  const [draft, setDraft] = useState<{ orders: PortfolioOrder[]; day: string; on: Record<string, boolean>; qty: Record<string, string>; price: Record<string, string> } | null>(null)
  const refresh = () => { for (const k of ['portfolio-trades', 'positions', 'portfolios']) qc.invalidateQueries({ queryKey: [k] }) }
  const place = useMutation({
    mutationFn: placePortfolioTrades,
    onSuccess: (r) => { setDraft(null); refresh(); toast(`${r.recorded} trade${r.recorded === 1 ? '' : 's'} recorded`) },
    onError: (e) => toast((e as Error).message, 'error'),
  })
  const undo = useMutation({
    mutationFn: undoPortfolioTrades,
    onSuccess: (r) => { refresh(); toast(`${r.removed} recorded trade${r.removed === 1 ? '' : 's'} taken back`) },
    onError: (e) => toast((e as Error).message, 'error'),
  })
  const d = q.data
  if (q.isPending) return <Skeleton className="h-40" />
  if (q.isError && !d) return <Card className="px-4 py-3 text-sm text-rose-300">Could not load your trades: {q.error.message}. This does not mean there is nothing to trade; the page tries again every minute.</Card>
  if (d?.waiting && !d.orders.length) return <Card className="px-4 py-3 text-sm text-zinc-300">The list of trades is not ready. {d.waiting}. It appears here once a run has fetched good prices.</Card>
  if (!d || (!d.orders.length && !d.holdings.length)) return null
  const orders = draft?.orders ?? d.orders        // the list stays still while you type
  const start = () => setDraft({ orders: d.orders, day: todayLocal(), on: Object.fromEntries(d.orders.map((o) => [id(o), true])),
    qty: Object.fromEntries(d.orders.map((o) => [id(o), String(units(o))])),
    price: Object.fromEntries(d.orders.map((o) => [id(o), o.price == null ? '' : String(Number(o.price.toFixed(o.price < 10 ? 4 : 2)))])) })
  const save = () => {
    if (!draft) return
    const fills = draft.orders.filter((o) => draft.on[id(o)]).map((o) => ({ key: o.key, symbol: o.symbol, side: o.side,
      qty: Number(draft.qty[id(o)].replace(',', '.')), price: Number(draft.price[id(o)].replace(',', '.')) }))
    if (!fills.length) return toast('Tick the trades you placed', 'error')
    if (fills.some((f) => !(f.qty > 0) || !(f.price > 0))) return toast('Every ticked trade needs a quantity and a price above 0', 'error')
    place.mutate({ traded_on: draft.day, fills })
  }
  const held = d.holdings.reduce((a, h) => a + (h.value ?? 0), 0)
  const last = d.holdings.length > 0 && !draft && (
    <Button size="sm" variant="ghost" onClick={() => undo.mutate()} disabled={undo.isPending}>Take back the last confirmation</Button>)
  if (!orders.length) return (
    <Card className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
      <p className="flex items-center gap-2 text-sm text-zinc-300"><Check className="size-4 shrink-0 self-start text-emerald-400" />
        <span>{d.waiting ? 'No trades listed' : 'Your portfolios match their plan'}: {d.holdings.length} holding{d.holdings.length === 1 ? '' : 's'}, {usd(held)}. {d.waiting ? `Not complete yet: ${d.waiting}.` : 'Nothing to trade until the next check.'}{!!d.money_waiting && (d.money_waiting > 0 ? ` The ${usd(d.money_waiting)} you added since your last trades goes to work then.` : ` It then sells for the ${usd(-d.money_waiting)} you took out since your last trades.`)}</span></p>
      {last}
    </Card>
  )
  return (
    <Card>
      <CardHeader title={`Trades to place (${orders.length})`}
        sub={`What the portfolios ask for since their last weekly check, sized on ${usd(d.capital)} at ${orders.some((o) => o.live_at) ? 'live prices' : 'the last closing prices'}. Place them at your broker, sells first, then confirm them here.`}
        right={draft ? undefined : <Button size="sm" onClick={start}>I placed these</Button>} />
      {d.waiting && <p className="px-4 pb-3 text-sm text-amber-300">Not complete yet. {d.waiting}. Those trades appear once a run has fetched good prices.</p>}
      {!draft && <CheckSoon next={d.checked_next} orders={orders} />}
      {!draft && !d.holdings.length && <SimpleMix fees={d.fees} />}
      <div className="overflow-x-auto">
        <table aria-label="Trades to place" className="w-full text-sm">
          <thead className="text-xs text-zinc-500"><tr>
            {draft && <th className="w-8 px-2 py-1.5"><span className="sr-only">Placed</span></th>}
            <th className={clsx('py-1.5 text-left font-medium', draft ? 'px-2 sm:px-4' : 'px-4')}>Trade</th><th className="hidden px-2 py-1.5 text-left font-medium sm:table-cell">For</th>
            <th className="px-2 py-1.5 text-right font-medium">Units</th><th className="px-2 py-1.5 text-right font-medium">{draft ? 'Your price' : 'Price'}</th>
            {!draft && <th className="px-4 py-1.5 text-right font-medium">Amount</th>}</tr></thead>
          <tbody className="divide-y divide-zinc-800/60">{orders.map((o) => (
            <tr key={id(o)} className={clsx(draft && !draft.on[id(o)] && 'opacity-40')}>
              {draft && <td className="px-2 py-2 text-center"><input type="checkbox" aria-label={`Placed ${o.symbol} for ${o.portfolio}`} checked={draft.on[id(o)]}
                className="size-4 accent-[var(--color-accent)]" onChange={(e) => setDraft({ ...draft, on: { ...draft.on, [id(o)]: e.target.checked } })} /></td>}
              <td className={clsx('py-2', draft ? 'px-2 sm:px-4' : 'px-4')}><span className={clsx('font-semibold', o.side === 'buy' ? 'text-emerald-300' : 'text-rose-300')}>{o.side === 'buy' ? 'Buy' : 'Sell'}</span>
                {' '}<span className="font-semibold text-zinc-100">{o.symbol}</span>
                <span className="ml-1.5 hidden text-xs text-zinc-500 sm:inline">{ASSET_NAME[o.stands_for ?? o.symbol] ?? ''}</span>
                {o.name && <span className={clsx('text-xs text-zinc-500', draft ? 'hidden sm:block' : 'block')}>{o.name}, <span className="num select-all">{o.isin}</span></span>}</td>
              <td className="hidden px-2 py-2 text-xs text-zinc-400 sm:table-cell">{o.portfolio}</td>
              {draft ? (<>
                <td className="px-2 py-1.5 text-right"><input aria-label={`Units of ${o.symbol} for ${o.portfolio}`} inputMode="decimal" className={input} value={draft.qty[id(o)]}
                  onChange={(e) => setDraft({ ...draft, qty: { ...draft.qty, [id(o)]: e.target.value } })} /></td>
                <td className="px-2 py-1.5 text-right"><input aria-label={`Price of ${o.symbol} for ${o.portfolio}`} inputMode="decimal" className={input} value={draft.price[id(o)]}
                  onChange={(e) => setDraft({ ...draft, price: { ...draft.price, [id(o)]: e.target.value } })} /></td>
              </>) : (<>
                <td className="num px-2 py-2 text-right">{units(o)}</td>
                <td className="num px-2 py-2 text-right text-zinc-300">{o.price == null ? '—' : fmtPrice(o.price)}</td>
                <td className="num px-4 py-2 text-right text-zinc-100">{usd(o.amount)}</td>
              </>)}
            </tr>
          ))}</tbody>
        </table>
      </div>
      {draft ? (
        <div className="flex flex-wrap items-center gap-3 border-t border-zinc-800/80 px-4 py-3">
          <label className="flex items-center gap-2 text-xs text-zinc-400">Traded on
            <input type="date" className={clsx(input, 'w-36')} value={draft.day} max={todayLocal()} onChange={(e) => setDraft({ ...draft, day: e.target.value })} /></label>
          <Button size="sm" onClick={save} disabled={place.isPending}>Save these trades</Button>
          <Button size="sm" variant="ghost" onClick={() => setDraft(null)}>Cancel</Button>
          <p className="text-xs text-zinc-500">Unticked trades are left out until the next check.</p>
        </div>
      ) : (<>
        {!!d.holdings.length && <SimpleMix fees={d.fees} placed />}
        {!d.holdings.length && !d.simple && <AllAtOnce />}
        <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
          <p className="max-w-3xl text-xs text-zinc-500"><Hours hours={d.hours} />{d.funds === 'european'
            ? 'European funds in US dollars, London Stock Exchange; search by the code (ISIN) if your broker lists another exchange, and enter the price in dollars. Coins any time.'
            : <>Coins trade any time. Broker in the EU or the UK? It won’t sell you these funds: <Link to="/admin?tab=settings" className="text-accent underline-offset-2 hover:underline">switch to European ones</Link>.</>}
            {' '}The hour doesn’t matter, and a day or two late cost nothing in the past; a week late made the worst drop 4 points deeper. Nothing is sent to a broker from here.<FeeLine fees={d.fees} /></p>{last}
        </div>
      </>)}
    </Card>
  )
}
