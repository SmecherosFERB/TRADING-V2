import { useState } from 'react'
import clsx from 'clsx'
import type { Odds } from '../lib/types'
import { fmtDate, fmtPct, fmtR } from '../lib/format'
import { OUTCOME_LABEL } from '../lib/labels'
import { Badge, Card, CardHeader, Stat } from './ui'

function Column({ title, odds, showMc, note }: { title: string; odds: Odds | null; showMc?: boolean; note?: string }) {
  if (!odds || odds.n === 0)
    return (
      <div className="space-y-1">
        <div className="text-xs font-medium uppercase tracking-wide text-zinc-500">{title}</div>
        <div className="text-sm text-zinc-500">Fără cazuri istorice încă.</div>
      </div>
    )
  const exp = odds.expectancy
  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2">
        <div className="text-xs font-medium uppercase tracking-wide text-zinc-500">{title}</div>
        {odds.low_sample && <Badge tone="amber">Eșantion mic</Badge>}
      </div>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        <Stat label="Rată de câștig" value={fmtPct(odds.win_rate)} hint={`${odds.n} cazuri`} />
        <Stat label="Expectanță" value={fmtR(exp)} tone={exp == null ? undefined : exp > 0 ? 'green' : 'red'} />
        <Stat label="Câștig mediu" value={fmtR(odds.avg_r)} />
        {showMc && <Stat label="Șansă țintă înainte de stop" value={fmtPct(odds.mc_target_first)} hint="Monte Carlo, 10.000 de simulări" />}
        <Stat label="Neactivate" value={odds.not_triggered} />
      </div>
      {note && <p className="text-xs text-amber-300/80">{note}</p>}
    </div>
  )
}

export function OddsCard({ symbol, setup }: { symbol: Odds; setup: Odds | null }) {
  const [open, setOpen] = useState(false)
  return (
    <Card>
      <CardHeader title="Time Machine — probabilitate istorică"
        sub="Toate dățile din ultimii 10 ani când a apărut același setup, simulate cu aceleași reguli (costuri incluse)." />
      <div className="grid gap-6 p-4 md:grid-cols-2">
        <Column title="Pe acest simbol" odds={symbol} showMc />
        <Column title="Setup pe tot universul" odds={setup}
          note="Atenție: calculat pe acțiunile/monedele de azi (supraviețuitori). Firmele delistate lipsesc, deci cifra e ușor optimistă." />
      </div>
      {symbol.cases.length > 0 && (
        <div className="border-t border-zinc-800 px-4 py-2">
          <button onClick={() => setOpen((o) => !o)} className="text-xs text-zinc-400 hover:text-zinc-200">
            {open ? 'Ascunde' : 'Arată'} cazurile istorice ({symbol.cases.length})
          </button>
          {open && (
            <table className="mt-2 w-full text-sm">
              <thead><tr className="text-left text-xs text-zinc-500"><th className="py-1">Data</th><th>Rezultat</th><th className="text-right">R</th></tr></thead>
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
