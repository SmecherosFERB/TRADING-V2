import { Link, useNavigate } from 'react-router'
import { AnimatePresence, motion } from 'motion/react'
import { CalendarClock, ShieldAlert } from 'lucide-react'
import type { Signal } from '../lib/types'
import type { SignalRow } from '../lib/group'
import { SETUP_LABEL } from '../lib/labels'
import { fmtDate, fmtPrice, fmtR, todayLocal } from '../lib/format'
import { ActionBadge, actionOf, isOrder, isWatchOnly, orderLine } from './ActionBadge'
import { Sparkline } from './Sparkline'
import { OddsSummary, bestOdds } from './OddsSummary'
import { scoreColor } from './ScoreRing'

/** A report within the next two weeks (the date is refreshed in every run while the order waits). */
function earningsSoon(day: string | null | undefined): boolean {
  if (!day) return false
  const days = (Date.parse(`${day}T00:00:00`) - Date.parse(`${todayLocal()}T00:00:00`)) / 86_400_000
  return days >= 0 && days <= 14
}

/** The order for BUY actions, else the first reason. */
export function ActionDetail({ s, className }: { s: Signal; className?: string }) {
  const a = actionOf(s)
  const text = isOrder(a) ? orderLine(s) : s.action_now?.reasons[0]
  if (!text || isWatchOnly(s)) return null        // the list says it once, above
  const tone = a === 'short' || a === 'short_half' ? 'text-violet-200/80' : isOrder(a) ? 'text-emerald-200/80' : 'text-zinc-400'
  return <div className={`text-xs ${tone} ${className ?? ''}`}>{text}</div>
}

/** The symbol's other setups today, each a link to its own signal. */
function OtherSetups({ others, className }: { others?: Signal[]; className?: string }) {
  if (!others?.length) return null
  return (
    <div className={`flex flex-wrap gap-1 ${className ?? ''}`}>
      {others.map((o) => (
        <Link key={o.id} to={`/signal/${o.id}`} onClick={(e) => e.stopPropagation()}
          className="rounded-md bg-zinc-800/80 px-1.5 py-0.5 text-[11px] text-zinc-400 ring-1 ring-zinc-700/60 hover:text-zinc-200">
          also: {SETUP_LABEL[o.setup] ?? o.setup} · {Math.round(o.score)}
        </Link>
      ))}
    </div>
  )
}

function ActionCell({ s }: { s: Signal }) {
  return <div className="space-y-1"><ActionBadge action={actionOf(s)} watchOnly={isWatchOnly(s)} /><ActionDetail s={s} className="max-w-56" /></div>
}

export function SignalsTable({ signals }: { signals: (Signal | SignalRow)[] }) {
  const nav = useNavigate()
  return (
    <div className="hidden overflow-x-auto sm:block">
      <table aria-label="Signals" className="w-full text-sm">
        <thead>
          <tr className="border-b border-zinc-800 text-left text-xs text-zinc-400">
            <th className="px-4 py-2 font-medium">Symbol</th>
            <th className="px-2 py-2 font-medium">Setup</th>
            <th className="px-2 py-2 text-right font-medium">Score</th>
            <th className="px-2 py-2 font-medium">Action</th>
            <th className="px-2 py-2 font-medium">History</th>
            <th className="px-2 py-2 text-right font-medium">Expectancy</th>
            <th className="hidden px-2 py-2 text-right font-medium md:table-cell">Entry / Stop</th>
            <th className="hidden px-4 py-2 font-medium lg:table-cell">60 days</th>
          </tr>
        </thead>
        <tbody>
          <AnimatePresence initial={false}>
          {signals.map((s, i) => {
            const exp = bestOdds(s).odds?.expectancy
            return (
              <motion.tr key={s.id} onClick={() => nav(`/signal/${s.id}`)} layout="position"
                initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0, transition: { delay: Math.min(i, 12) * 0.025 } }}
                exit={{ opacity: 0, x: 8, transition: { duration: 0.15 } }}
                className="group cursor-pointer border-b border-zinc-800/60 transition-colors hover:bg-zinc-800/40">
                <td className="px-4 py-2.5">
                  <div className="flex items-center gap-1.5 font-semibold text-zinc-100">
                    {s.symbol}
                    {earningsSoon(s.context?.earnings_date) && (
                      <span title={`Earnings on ${fmtDate(s.context!.earnings_date)}`}><CalendarClock className="size-3.5 text-amber-400" /></span>
                    )}
                    {s.vetoed && <span title="Vetoed"><ShieldAlert className="size-3.5 text-rose-400" /></span>}
                  </div>
                  <div className="max-w-60 truncate text-xs text-zinc-500" title={s.name ?? undefined}>{s.name ? `${s.name} · ` : ''}{s.market === 'stocks' ? 'Stock' : 'Crypto'}</div>
                </td>
                <td className="px-2 py-2.5 text-zinc-300">{SETUP_LABEL[s.setup] ?? s.setup}
                  <OtherSetups others={'others' in s ? s.others : undefined} className="mt-1" /></td>
                <td className="num px-2 py-2.5 text-right font-semibold" style={{ color: scoreColor(s.score) }}>{Math.round(s.score)}</td>
                <td className="px-2 py-2.5"><ActionCell s={s} /></td>
                <td className="px-2 py-2.5"><OddsSummary s={s} /></td>
                <td className={`num px-2 py-2.5 text-right ${exp == null ? 'text-zinc-500' : exp > 0 ? 'text-emerald-400' : 'text-rose-400'}`}>{fmtR(exp)}</td>
                <td className="num hidden px-2 py-2.5 text-right text-zinc-300 md:table-cell">
                  {fmtPrice(s.entry)} <span className="text-zinc-600">/</span> <span className="text-rose-300">{fmtPrice(s.stop)}</span>
                </td>
                <td className="hidden px-4 py-2.5 lg:table-cell"><Sparkline id={s.id} /></td>
              </motion.tr>
            )
          })}
          </AnimatePresence>
        </tbody>
      </table>
    </div>
  )
}

/** Phone layout: one card per signal instead of the wide table. */
export function SignalCards({ signals }: { signals: (Signal | SignalRow)[] }) {
  return (
    <ul aria-label="Signals list" className="divide-y divide-zinc-800/70 sm:hidden">
      <AnimatePresence initial={false}>
      {signals.map((s) => {
        const exp = bestOdds(s).odds?.expectancy
        return (
          <motion.li key={s.id} layout="position" initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }} transition={{ duration: 0.2 }} className="overflow-hidden">
            <Link to={`/signal/${s.id}`} className="block px-4 py-3 transition active:bg-zinc-800/50">
              <div className="flex items-center gap-2">
                <span className="text-base font-semibold text-zinc-100">{s.symbol}</span>
                {s.name && <span className="min-w-0 truncate text-xs text-zinc-500">({s.name})</span>}
                {s.vetoed && <ShieldAlert className="size-3.5 text-rose-400" aria-label="Vetoed" />}
                <ActionBadge action={actionOf(s)} watchOnly={isWatchOnly(s)} />
                <span className="num ml-auto text-lg font-semibold" style={{ color: scoreColor(s.score) }}>{Math.round(s.score)}</span>
              </div>
              <div className="mt-0.5 text-xs text-zinc-400">{SETUP_LABEL[s.setup] ?? s.setup} · {s.market === 'stocks' ? 'Stock' : 'Crypto'}</div>
              <ActionDetail s={s} className="mt-1.5" />
              <div className="mt-2 grid grid-cols-3 gap-2 text-xs">
                <div><div className="text-zinc-500">Entry / Stop</div>
                  <div className="num text-zinc-200">{fmtPrice(s.entry)} <span className="text-rose-300">/ {fmtPrice(s.stop)}</span></div></div>
                <div><div className="text-zinc-500">History</div><div className="text-zinc-200"><OddsSummary s={s} /></div></div>
                <div className="text-right"><div className="text-zinc-500">Expectancy</div>
                  <div className={`num ${exp == null ? 'text-zinc-500' : exp > 0 ? 'text-emerald-400' : 'text-rose-400'}`}>{fmtR(exp)}</div></div>
              </div>
            </Link>
            <OtherSetups others={'others' in s ? s.others : undefined} className="px-4 pb-3" />
          </motion.li>
        )
      })}
      </AnimatePresence>
    </ul>
  )
}
