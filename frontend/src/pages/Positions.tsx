import { useState } from 'react'
import { Link } from 'react-router'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import clsx from 'clsx'
import { Check, Trash2 } from 'lucide-react'
import { ApiError, closePosition, deletePosition, dismissAlert, getPositions, updateStop } from '../lib/api'
import type { Position } from '../lib/types'
import { fmtDate, fmtMoney, fmtPrice, fmtQty, fmtR, todayLocal } from '../lib/format'
import { useToast } from '../components/Toast'
import { TradePath } from '../components/TradePath'
import { PortfolioRiskCard } from '../components/PortfolioRiskCard'
import { HoldingsCard } from '../components/HoldingsCard'
import { AccountHero } from '../components/AccountHero'
import { AnimatePresence, motion } from 'motion/react'
import { Button, Card, CardHeader, EmptyState, IconButton, Skeleton, Stat } from '../components/ui'

const input = 'w-24 rounded-lg border border-zinc-700 bg-zinc-950 px-2 py-1 text-sm text-zinc-100 outline-none focus:border-accent'

function StopEditor({ p }: { p: Position }) {
  const [v, setV] = useState(fmtPrice(p.stop).replace(/,/g, ''))
  const qc = useQueryClient()
  const toast = useToast()
  const m = useMutation({
    mutationFn: (stop: number) => updateStop(p.id, stop),
    onSuccess: () => { toast('Stop updated'); qc.invalidateQueries({ queryKey: ['positions'] }) },
    onError: (e) => toast(`Error: ${e.message}`, 'error'),
  })
  const changed = Number(v) !== Number(fmtPrice(p.stop).replace(/,/g, ''))
  return (
    <div className="flex items-center gap-1">
      <input aria-label={`Stop for ${p.symbol}`} inputMode="decimal" className={input} value={v} onChange={(e) => setV(e.target.value)} />
      {changed && <Button size="sm" variant="secondary" onClick={() => (Number(v) > 0 ? m.mutate(Number(v)) : toast('Enter a stop price above 0', 'error'))}><Check className="size-3.5" />Save</Button>}
    </div>
  )
}

function CloseForm({ p, onDone }: { p: Position; onDone: () => void }) {
  const [px, setPx] = useState('')
  const [day, setDay] = useState(todayLocal())
  const [error, setError] = useState<string | null>(null)
  const qc = useQueryClient()
  const m = useMutation({
    mutationFn: () => closePosition(p.id, Number(px), day),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['positions'] }); qc.invalidateQueries({ queryKey: ['signals'] })
      qc.invalidateQueries({ queryKey: ['signal'] }); onDone()
    },
    onError: (e) => setError(e instanceof ApiError ? e.message : 'Could not close the position'),
  })
  return (
    <div className="mt-2 flex flex-wrap items-end gap-2 rounded-xl border border-zinc-800 bg-zinc-950/60 p-3">
      <div><label htmlFor={`cx-${p.id}`} className="mb-1 block text-xs text-zinc-400">Exit price</label>
        <input id={`cx-${p.id}`} inputMode="decimal" className={input} value={px} onChange={(e) => setPx(e.target.value)} /></div>
      <div><label htmlFor={`cd-${p.id}`} className="mb-1 block text-xs text-zinc-400">Date</label>
        <input id={`cd-${p.id}`} type="date" className={clsx(input, 'w-36')} value={day} onChange={(e) => setDay(e.target.value)} /></div>
      <Button size="sm" onClick={() => (Number(px) > 0 ? m.mutate() : setError('Enter the exit price'))} disabled={m.isPending}>Confirm close</Button>
      <Button size="sm" variant="ghost" onClick={onDone}>Cancel</Button>
      {error && <p role="alert" className="w-full text-xs text-rose-400">{error}</p>}
    </div>
  )
}

function OpenRow({ p }: { p: Position }) {
  const [closing, setClosing] = useState(false)
  const qc = useQueryClient()
  const toast = useToast()
  const dismiss = useMutation({
    mutationFn: (aid: number) => dismissAlert(p.id, aid),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['positions'] }),
    onError: (e) => toast(`Could not dismiss: ${e.message}`, 'error'),
  })
  const remove = useMutation({
    mutationFn: () => deletePosition(p.id),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['positions'] }); qc.invalidateQueries({ queryKey: ['signals'] }) },
  })
  const askDelete = () => {
    if (window.confirm(`Delete the ${p.symbol} position? Use this only for a position recorded by mistake — it will not count in your results.`)) remove.mutate()
  }
  return (
    <li id={`position-${p.id}`} className="scroll-mt-24 space-y-2 px-4 py-3">
      <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
        <Link to={`/signal/${p.signal_id}`} title={p.name ?? undefined} className="w-24 text-base font-semibold text-zinc-100 hover:underline">{p.symbol}{p.name && <span className="block truncate text-xs font-normal text-zinc-500">{p.name}</span>}{p.direction === 'short' && <span className="ml-1.5 rounded bg-violet-500/20 px-1.5 py-0.5 text-xs text-violet-200">Short</span>}</Link>
        <Stat label="Entry" value={fmtPrice(p.entry)} hint={`${fmtQty(p.qty, p.market)} × · ${fmtDate(p.opened_at)}`} />
        <Stat label="Last" value={fmtPrice(p.last)} hint={p.last_date ? fmtDate(p.last_date) : 'after that day’s close'} />
        <Stat label="Now" value={fmtR(p.r_now)} tone={(p.r_now ?? 0) >= 0 ? 'green' : 'red'} hint={p.pnl_now != null ? `P&L ${fmtMoney(p.pnl_now)}` : undefined} />
        <div><div className="text-xs text-zinc-400">Stop</div><StopEditor p={p} /></div>
        <Stat label="Target" value={fmtPrice(p.target)} hint={`${p.days_held} trading days held`} />
        <div className="ml-auto flex items-center gap-1">
          <Button size="sm" variant="secondary" aria-label={`I sold it — close ${p.symbol}`} onClick={() => setClosing(true)}>I sold it</Button>
          <IconButton label={`Delete ${p.symbol} (recorded by mistake)`} icon={Trash2} variant="danger" onClick={askDelete} />
        </div>
      </div>
      <TradePath entry={p.entry} stop={p.stop} target={p.target} last={p.last} r={p.r_now} short={p.direction === 'short'} />
      {p.alerts.length > 0 && (
        <ul className="space-y-1.5">
          <AnimatePresence initial={false}>
          {p.alerts.map((a) => (
            <motion.li key={a.id} layout exit={{ opacity: 0, height: 0, marginTop: 0, transition: { duration: 0.2 } }}
              className={clsx('flex flex-wrap items-center gap-2 overflow-hidden rounded-lg px-3 py-2 text-sm ring-1 ring-inset',
              a.level === 'sell' ? 'bg-rose-500/10 text-rose-200 ring-rose-500/30' : 'bg-amber-500/10 text-amber-200 ring-amber-500/30')}>
              <span className="flex-1">{a.text}</span>
              <Button size="sm" variant="ghost" aria-label={`Keep ${p.symbol} position — dismiss: ${a.text}`} onClick={() => dismiss.mutate(a.id)}>Keep position (dismiss)</Button>
            </motion.li>
          ))}
          </AnimatePresence>
        </ul>
      )}
      <AnimatePresence>
        {closing && (
          <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0 }}
            transition={{ duration: 0.22, ease: 'easeOut' }} className="overflow-hidden">
            <CloseForm p={p} onDone={() => setClosing(false)} />
          </motion.div>
        )}
      </AnimatePresence>
    </li>
  )
}

export default function Positions() {
  const q = useQuery({ queryKey: ['positions'], queryFn: getPositions })
  const d = q.data
  if (q.isError && !d) return <Card><EmptyState title="Could not load your positions">{(q.error as Error).message} — try again in a moment.</EmptyState></Card>
  if (!d) return <Skeleton className="h-64" />
  // the standard plan: all the money is in the portfolios and no signal was ever bought, so nothing below would say anything
  const signals = d.open.length > 0 || d.closed.length > 0 || (d.cash?.portfolio_pct ?? 0) < 100
  const used = Math.min(100, (d.risk.open_risk_pct / d.risk.max_pct) * 100)
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-zinc-50">My positions</h1>
        <p className="text-sm text-zinc-400">{signals ? 'What you hold: the portfolios and the signals you bought. After every run the app checks the signals and raises SELL alerts.' : 'What the portfolios hold, and what your account is worth.'}</p>
      </div>
      <AccountHero />
      {signals && <Card className="grid grid-cols-1 gap-4 p-4 sm:grid-cols-3">
        <div className="sm:col-span-2">
          <div className="flex items-baseline justify-between text-xs text-zinc-400">
            <span>Open risk</span><span className="num text-zinc-200">{d.risk.open_risk_pct.toFixed(1)}% of {d.risk.max_pct}% ({fmtMoney(d.risk.open_risk)} at risk)</span>
          </div>
          <div role="meter" aria-label="Open risk" aria-valuemin={0} aria-valuemax={d.risk.max_pct} aria-valuenow={d.risk.open_risk_pct}
            aria-valuetext={`${d.risk.open_risk_pct.toFixed(1)}% of ${d.risk.max_pct}%`} className="mt-2 h-2 overflow-hidden rounded-full bg-zinc-800">
            <motion.div className={clsx('h-full rounded-full', used >= 90 ? 'bg-rose-500' : used >= 60 ? 'bg-amber-400' : 'bg-emerald-500')}
              initial={{ width: 0 }} animate={{ width: `${used}%` }} transition={{ duration: 0.9, ease: [0.22, 1, 0.36, 1] }} />
          </div>
          <p className="mt-1.5 text-xs text-zinc-500">New BUYs are resized or wait when this limit, the position count or the per-sector limit is reached.</p>
        </div>
        <div className="space-y-3">
          <Stat label="Open signal positions" value={`${d.risk.positions} / ${d.risk.max_positions}`} />
          {d.cash?.check && (
            <Stat label="Free cash for new BUYs" value={<span className={d.cash.free < -1 ? 'text-rose-400' : undefined}>${fmtMoney(Math.max(0, d.cash.free))}</span>}
              hint={d.cash.portfolio_pct >= 100 ? 'the portfolios use all of your capital' : d.cash.portfolio_pct ? `after the portfolios (${d.cash.portfolio_pct}% of capital) and open positions` : 'after open positions'} />
          )}
        </div>
      </Card>}
      <PortfolioRiskCard />
      <HoldingsCard />
      {signals ? <><Card>
        <CardHeader title={`Open signals (${d.open.length})`} />
        {d.open.length ? <ul className="divide-y divide-zinc-800/70">{d.open.map((p) => <OpenRow key={p.id} p={p} />)}</ul> : (
          <EmptyState title="No open positions">On a signal page, press “I bought this” after you place the order with your broker.</EmptyState>
        )}
      </Card>
      <Card>
        <CardHeader title={`Closed signals (${d.closed.length})`}
          sub={d.summary.n ? `Your results: ${d.summary.n} trades · win rate ${Math.round((d.summary.win_rate ?? 0) * 100)}% · average ${fmtR(d.summary.avg_r)} · P&L ${fmtMoney(d.summary.total_pnl)}` : undefined} />
        {d.closed.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs text-zinc-400"><tr>
                <th className="px-4 py-2 font-medium">Symbol</th><th className="px-4 py-2 font-medium">Bought</th>
                <th className="px-4 py-2 font-medium">Sold</th><th className="px-4 py-2 text-right font-medium">R</th>
                <th className="px-4 py-2 text-right font-medium">P&L</th>
              </tr></thead>
              <tbody className="divide-y divide-zinc-800/70">
                {d.closed.map((p) => (
                  <tr key={p.id} id={`position-${p.id}`} className="scroll-mt-24">
                    <td className="px-4 py-2 font-medium text-zinc-100">{p.symbol}</td>
                    <td className="num px-4 py-2 text-zinc-300">{fmtPrice(p.entry)} · {fmtDate(p.opened_at)}</td>
                    <td className="num px-4 py-2 text-zinc-300">{fmtPrice(p.exit_price)} · {fmtDate(p.closed_at)}</td>
                    <td className={clsx('num px-4 py-2 text-right', (p.r_now ?? 0) >= 0 ? 'text-emerald-300' : 'text-rose-300')}>{fmtR(p.r_now)}</td>
                    <td className="num px-4 py-2 text-right text-zinc-200">{fmtMoney(p.pnl_now)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <EmptyState title="No closed positions yet" />}
      </Card></> : (
        <p className="px-1 text-sm text-zinc-500">Bought one of the daily signals as well? Press “I bought this” on its page and it is followed here: its stop, its target and when to sell.</p>
      )}
    </div>
  )
}
