import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { getPositions, getTrackedTrades } from '../lib/api'
import type { Position, TrackedTrade } from '../lib/types'
import { SETUP_LABEL } from '../lib/labels'
import { fmtDate, fmtMoney, fmtPrice, fmtQty, fmtR } from '../lib/format'
import { Badge, Button, Card, CardHeader, EmptyState, Skeleton, ToggleChip } from './ui'

/** Plain-language result of a tracked signal. */
export function resultOf(state: TrackedTrade['state'], r: number | null): string {
  if (state === 'target') return 'Win'
  if (state === 'stop') return 'Loss'
  if (state === 'expired') return (r ?? 0) > 0 ? 'Win (time exit)' : 'Loss (time exit)'
  if (state === 'trail') return (r ?? 0) > 0 ? 'Win (trailing exit)' : 'Loss (trailing exit)'
  if (state === 'not_triggered') return 'Not triggered'
  if (state === 'pending') return 'Waiting for entry'
  return 'In progress'
}

const tone = (label: string) => (label.startsWith('Win') ? 'green' : label.startsWith('Loss') ? 'red' : label === 'In progress' || label === 'Open' ? 'blue' : 'neutral')

type Filter = 'all' | 'wins' | 'losses' | 'open'
const FILTERS: { value: Filter; label: string; dot?: 'green' | 'amber' | 'red' }[] = [
  { value: 'all', label: 'All' }, { value: 'wins', label: 'Wins', dot: 'green' },
  { value: 'losses', label: 'Losses', dot: 'red' }, { value: 'open', label: 'Open / waiting', dot: 'amber' },
]
const matches = (f: Filter, label: string) =>
  f === 'all' || (f === 'wins' && label.startsWith('Win')) || (f === 'losses' && label.startsWith('Loss'))
  || (f === 'open' && !label.startsWith('Win') && !label.startsWith('Loss'))

const PAGE = 10

function Filters({ label, value, onChange, counts }: { label: string; value: Filter; onChange: (f: Filter) => void; counts: Record<Filter, number> }) {
  return (
    <div role="group" aria-label={label} className="flex flex-wrap gap-1.5">
      {FILTERS.map((f) => (
        <ToggleChip key={f.value} pressed={value === f.value} onClick={() => onChange(f.value)} dot={f.dot} count={counts[f.value]}>{f.label}</ToggleChip>
      ))}
    </div>
  )
}

function countAll(labels: string[]): Record<Filter, number> {
  return { all: labels.length, wins: labels.filter((l) => matches('wins', l)).length,
    losses: labels.filter((l) => matches('losses', l)).length, open: labels.filter((l) => matches('open', l)).length }
}

/** Columns a phone has no room for; the row opens the signal's page, which has them. */
const wide = (...c: string[]) => clsx(c, 'max-sm:hidden')
const th = 'px-3 py-2 font-medium'
const td = 'px-3 py-2'

function AutoTable({ market, setup }: { market: string; setup: string }) {
  const nav = useNavigate()
  const [filter, setFilter] = useState<Filter>('all')
  const [all, setAll] = useState(false)
  const q = useQuery({ queryKey: ['tracked-trades', market, setup], queryFn: () => getTrackedTrades({ market: market || undefined, setup: setup || undefined }) })
  const rows = (q.data ?? []).map((t) => ({ t, label: resultOf(t.state, t.r) }))
  const shown = rows.filter((x) => matches(filter, x.label))
  return (
    <Card>
      <CardHeader title="All signals picked automatically"
        sub="Every Confirmed / Watch signal the app tracked to its target, stop or 20-day exit (vetoed signals excluded). As if each had been taken."
        right={<Filters label="Filter automatic signals" value={filter} onChange={setFilter} counts={countAll(rows.map((x) => x.label))} />} />
      {q.isPending ? <div className="p-4"><Skeleton className="h-32" /></div> : !shown.length ? (
        <EmptyState title="No signals here yet">Signals appear as soon as a run produces Confirmed or Watch signals.</EmptyState>
      ) : (
        <div className="overflow-x-auto">
          <table aria-label="All signals picked automatically" className="w-full sm:min-w-[760px] text-left text-sm">
            <thead className="text-xs text-zinc-400"><tr>
              <th className={th}>Signal</th><th className={th}>Symbol</th><th className={wide(th)}>Setup</th>
              <th className={wide(th)}>Entry → exit</th><th className={wide(th)}>Dates</th><th className={clsx(th, 'text-right')}>R</th><th className={th}>Result</th>
            </tr></thead>
            <tbody className="divide-y divide-zinc-800/70">
              {(all ? shown : shown.slice(0, PAGE)).map(({ t, label }) => (
                <tr key={t.id} onClick={() => nav(`/signal/${t.id}`)} className="cursor-pointer transition hover:bg-zinc-800/40">
                  <td className={clsx(td, 'text-zinc-400')}>{fmtDate(t.signal_date)}</td>
                  <td className={clsx(td, 'font-semibold text-zinc-100')}><Link to={`/signal/${t.id}`} onClick={(e) => e.stopPropagation()}>{t.symbol}</Link><span className="ml-1 text-xs font-normal text-zinc-500">{t.name ? `(${t.name}) · ` : ''}{t.market === 'stocks' ? 'Stock' : 'Crypto'}</span>{t.direction === 'short' && <Badge tone="violet" className="ml-1.5">Short</Badge>}</td>
                  <td className={wide(td, 'text-zinc-300')}>{SETUP_LABEL[t.setup] ?? t.setup}</td>
                  <td className={wide(td, 'num text-zinc-300')}>
                    {t.entry_price != null ? fmtPrice(t.entry_price) : <span className="text-zinc-500">{fmtPrice(t.entry)} (planned)</span>}
                    {t.exit_price != null && <> → {fmtPrice(t.exit_price)}</>}
                  </td>
                  <td className={wide(td, 'text-xs text-zinc-400')}>{t.entry_date ? `${fmtDate(t.entry_date)}${t.exit_date ? ` → ${fmtDate(t.exit_date)}` : ''}` : '—'}</td>
                  <td className={clsx(td, 'num text-right', t.r == null ? 'text-zinc-500' : t.r > 0 ? 'text-emerald-300' : 'text-rose-300')}>{fmtR(t.r)}</td>
                  <td className={td}><Badge tone={tone(label)}>{label}</Badge></td>
                </tr>
              ))}
            </tbody>
          </table>
          {!all && shown.length > PAGE && (
            <div className="border-t border-zinc-800/80 p-3 text-center"><Button variant="ghost" size="sm" onClick={() => setAll(true)}>Show all {shown.length}</Button></div>
          )}
        </div>
      )}
    </Card>
  )
}

const posLabel = (p: Position) => (p.status === 'open' ? 'Open' : (p.r_now ?? 0) > 0 ? 'Win' : 'Loss')

function MyTable({ market, setup }: { market: string; setup: string }) {
  const nav = useNavigate()
  const [filter, setFilter] = useState<Filter>('all')
  const q = useQuery({ queryKey: ['positions'], queryFn: getPositions })
  const rows = [...(q.data?.open ?? []), ...(q.data?.closed ?? [])]
    .filter((p) => (!market || p.market === market) && (!setup || p.setup === setup))
    .sort((a, b) => b.opened_at.localeCompare(a.opened_at))
    .map((p) => ({ p, label: posLabel(p) }))
  const shown = rows.filter((x) => matches(filter, x.label))
  const closed = rows.filter((x) => x.p.status === 'closed')
  const wins = closed.filter((x) => x.label === 'Win').length
  const pnl = closed.reduce((a, x) => a + (x.p.pnl_now ?? 0), 0)
  return (
    <Card>
      <CardHeader title="My trades (I bought this)"
        sub={closed.length ? `${closed.length} closed · ${Math.round((wins / closed.length) * 100)}% wins · P&L ${fmtMoney(pnl)}` : 'Positions you recorded with “I bought this”.'}
        right={<Filters label="Filter my trades" value={filter} onChange={setFilter} counts={countAll(rows.map((x) => x.label))} />} />
      {q.isPending ? <div className="p-4"><Skeleton className="h-24" /></div> : !shown.length ? (
        <EmptyState title="No trades here yet">On a signal page, press “I bought this” after you place the order with your broker.</EmptyState>
      ) : (
        <div className="overflow-x-auto">
          <table aria-label="My trades" className="w-full sm:min-w-[760px] text-left text-sm">
            <thead className="text-xs text-zinc-400"><tr>
              <th className={th}>Bought</th><th className={th}>Symbol</th><th className={wide(th)}>Setup</th><th className={wide(th)}>Entry → exit</th>
              <th className={wide(th)}>Quantity</th><th className={clsx(th, 'text-right')}>R</th><th className={clsx(th, 'text-right')}>P&L</th><th className={th}>Result</th>
            </tr></thead>
            <tbody className="divide-y divide-zinc-800/70">
              {shown.map(({ p, label }) => (
                <tr key={p.id} onClick={() => nav(`/signal/${p.signal_id}`)} className="cursor-pointer transition hover:bg-zinc-800/40">
                  <td className={clsx(td, 'text-zinc-400')}>{fmtDate(p.opened_at)}{p.closed_at ? ` → ${fmtDate(p.closed_at)}` : ''}</td>
                  <td className={clsx(td, 'font-semibold text-zinc-100')}><Link to={`/signal/${p.signal_id}`} onClick={(e) => e.stopPropagation()}>{p.symbol}</Link>{p.name && <span className="ml-1 text-xs font-normal text-zinc-500">({p.name})</span>}{p.direction === 'short' && <Badge tone="violet" className="ml-1.5">Short</Badge>}</td>
                  <td className={wide(td, 'text-zinc-300')}>{SETUP_LABEL[p.setup] ?? p.setup}</td>
                  <td className={wide(td, 'num text-zinc-300')}>{fmtPrice(p.entry)} → {p.exit_price != null ? fmtPrice(p.exit_price) : <span className="text-zinc-500">{fmtPrice(p.last)} now</span>}</td>
                  <td className={wide(td, 'num text-zinc-300')}>{fmtQty(p.qty, p.market)}</td>
                  <td className={clsx(td, 'num text-right', p.r_now == null ? 'text-zinc-500' : p.r_now > 0 ? 'text-emerald-300' : 'text-rose-300')}>{fmtR(p.r_now)}</td>
                  <td className={clsx(td, 'num text-right text-zinc-200')}>{p.pnl_now != null ? fmtMoney(p.pnl_now) : '—'}</td>
                  <td className={td}><Badge tone={tone(label)}>{label}</Badge></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  )
}

export function TradeTables({ market, setup }: { market: string; setup: string }) {
  return (
    <div className="space-y-5">
      <AutoTable market={market} setup={setup} />
      <MyTable market={market} setup={setup} />
    </div>
  )
}
