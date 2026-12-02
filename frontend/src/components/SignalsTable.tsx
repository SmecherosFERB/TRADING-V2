import { useNavigate } from 'react-router'
import { CalendarClock, ShieldAlert } from 'lucide-react'
import type { Signal } from '../lib/types'
import { SETUP_LABEL } from '../lib/labels'
import { fmtPrice, fmtR } from '../lib/format'
import { StatusBadge } from './StatusBadge'
import { Sparkline } from './Sparkline'
import { OddsSummary, bestOdds } from './OddsSummary'
import { scoreColor } from './ScoreRing'

export function SignalsTable({ signals }: { signals: Signal[] }) {
  const nav = useNavigate()
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-zinc-800 text-left text-xs uppercase tracking-wide text-zinc-500">
            <th className="px-4 py-2 font-medium">Symbol</th>
            <th className="px-2 py-2 font-medium">Setup</th>
            <th className="px-2 py-2 text-right font-medium">Score</th>
            <th className="px-2 py-2 font-medium">Status</th>
            <th className="px-2 py-2 font-medium">History</th>
            <th className="px-2 py-2 text-right font-medium">Expectancy</th>
            <th className="hidden px-2 py-2 text-right font-medium md:table-cell">Entry / Stop</th>
            <th className="hidden px-4 py-2 font-medium lg:table-cell">60 days</th>
          </tr>
        </thead>
        <tbody>
          {signals.map((s) => {
            const exp = bestOdds(s).odds?.expectancy
            return (
              <tr key={s.id} onClick={() => nav(`/signal/${s.id}`)}
                className="cursor-pointer border-b border-zinc-800/60 transition hover:bg-zinc-800/40">
                <td className="px-4 py-2.5">
                  <div className="flex items-center gap-1.5 font-semibold text-zinc-100">
                    {s.symbol}
                    {s.context?.earnings_in_days != null && s.context.earnings_in_days >= 0 && s.context.earnings_in_days <= 10 && (
                      <span title={`Earnings in ${s.context.earnings_in_days} trading days`}><CalendarClock className="size-3.5 text-amber-400" /></span>
                    )}
                    {s.vetoed && <span title="Vetoed"><ShieldAlert className="size-3.5 text-rose-400" /></span>}
                  </div>
                  <div className="text-xs text-zinc-500">{s.market === 'stocks' ? 'Stock' : 'Crypto'}</div>
                </td>
                <td className="px-2 py-2.5 text-zinc-300">{SETUP_LABEL[s.setup] ?? s.setup}</td>
                <td className="num px-2 py-2.5 text-right font-semibold" style={{ color: scoreColor(s.score) }}>{Math.round(s.score)}</td>
                <td className="px-2 py-2.5"><StatusBadge status={s.status} /></td>
                <td className="px-2 py-2.5"><OddsSummary s={s} /></td>
                <td className={`num px-2 py-2.5 text-right ${exp == null ? 'text-zinc-500' : exp > 0 ? 'text-emerald-400' : 'text-rose-400'}`}>{fmtR(exp)}</td>
                <td className="num hidden px-2 py-2.5 text-right text-zinc-300 md:table-cell">
                  {fmtPrice(s.entry)} <span className="text-zinc-600">/</span> <span className="text-rose-300">{fmtPrice(s.stop)}</span>
                </td>
                <td className="hidden px-4 py-2.5 lg:table-cell"><Sparkline id={s.id} /></td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
