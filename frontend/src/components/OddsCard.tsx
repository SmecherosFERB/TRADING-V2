import { useState } from 'react'
import clsx from 'clsx'
import { ChevronDown } from 'lucide-react'
import type { Odds } from '../lib/types'
import { fmtDate, fmtPct, fmtR } from '../lib/format'
import { OUTCOME_LABEL } from '../lib/labels'
import { Badge, Button, Card, CardHeader, Stat } from './ui'

function Column({ title, odds, showMc, note, range }: { title: string; odds: Odds | null; showMc?: boolean; note?: string; range?: [number, number] | null }) {
  if (!odds || odds.n === 0)
    return (
      <div className="space-y-1">
        <div className="text-xs font-medium uppercase tracking-wide text-zinc-500">{title}</div>
        <div className="text-sm text-zinc-500">No historical cases yet.</div>
      </div>
    )
  const exp = odds.expectancy
  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2">
        <div className="text-xs font-medium uppercase tracking-wide text-zinc-500">{title}</div>
        {odds.low_sample && <Badge tone="amber">Small sample</Badge>}
      </div>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        <Stat label="Win rate" value={fmtPct(odds.win_rate)}
          hint={range ? `${odds.n} cases · 95% range ${Math.round(range[0] * 100)}–${Math.round(range[1] * 100)}%` : `${odds.n} cases`} />
        <Stat label="Expectancy" value={fmtR(exp)} tone={exp == null ? undefined : exp > 0 ? 'green' : 'red'} />
        <Stat label="Average win" value={fmtR(odds.avg_r)} />
        {showMc && <Stat label="Target before stop" value={fmtPct(odds.mc_target_first)} hint="Monte Carlo, 10,000 simulations" />}
        <Stat label="Not triggered" value={odds.not_triggered} />
      </div>
      {note && <p className="text-xs text-amber-300/80">{note}</p>}
    </div>
  )
}

export function OddsCard({ symbol, setup, ranges }: { symbol: Odds; setup: Odds | null; ranges?: { symbol: [number, number] | null; setup: [number, number] | null } }) {
  const [open, setOpen] = useState(false)
  return (
    <Card>
      <CardHeader title="Time Machine — historical odds"
        sub="Every time the same setup appeared in the last 10 years, simulated with the same rules (costs included)." />
      <div className="grid gap-6 p-4 md:grid-cols-2">
        <Column title="On this symbol" odds={symbol} showMc range={ranges?.symbol} />
        <Column title={`Setup across the universe${setup?.bucket === 'all' ? ' — all market states' : setup?.bucket ? ' — same market state' : ''}`} odds={setup} range={ranges?.setup}
          note="Note: computed on today's stocks/coins (survivors). Delisted names are missing, so this figure is slightly optimistic." />
      </div>
      {symbol.cases.length > 0 && (
        <div className="border-t border-zinc-800 px-4 py-2">
          <Button variant="ghost" size="sm" onClick={() => setOpen((o) => !o)} aria-expanded={open} className="-ml-3">
            <ChevronDown className={clsx('size-3.5 transition', open && 'rotate-180')} />
            {open ? 'Hide' : 'Show'} historical cases ({symbol.cases.length})
          </Button>
          {open && (
            <table className="mt-2 w-full text-sm">
              <thead><tr className="text-left text-xs text-zinc-500"><th className="py-1">Date</th><th>Result</th><th className="text-right">R</th></tr></thead>
              <tbody>
                {[...symbol.cases].reverse().map((c) => (
                  <tr key={c.signal_date} className="border-t border-zinc-800/60">
                    <td className="py-1 text-zinc-300">{fmtDate(c.signal_date)}</td>
                    <td className="text-zinc-400">{OUTCOME_LABEL[c.state] ?? c.state}</td>
                    <td className={clsx('num text-right', c.r > 0 ? 'text-emerald-400' : 'text-rose-400')}>{fmtR(c.r)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </Card>
  )
}
