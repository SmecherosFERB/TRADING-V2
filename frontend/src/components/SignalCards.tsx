import { Check, X } from 'lucide-react'
import type { Signal } from '../lib/types'
import { BREAKDOWN_LABEL, BREAKDOWN_MAX, CHECK_LABEL, OUTCOME_LABEL } from '../lib/labels'
import { fmtDate, fmtMoney, fmtPrice, fmtQty, fmtR } from '../lib/format'
import { Badge, Card, CardHeader, Stat } from './ui'

export function ChecklistCard({ s }: { s: Signal }) {
  return (
    <Card>
      <CardHeader title="De ce acest semnal" />
      <ul className="space-y-1.5 p-4 text-sm">
        {Object.entries(s.checks).map(([k, ok]) => (
          <li key={k} className="flex items-center gap-2">
            {ok ? <Check className="size-4 text-emerald-400" /> : <X className="size-4 text-rose-400" />}
            <span className={ok ? 'text-zinc-200' : 'text-zinc-500'}>{CHECK_LABEL[k] ?? k}</span>
          </li>
        ))}
      </ul>
      {s.reasons.length > 0 && (
        <div className="border-t border-zinc-800 px-4 py-3 text-xs text-zinc-400">
          {s.reasons.map((r) => <p key={r}>• {r}</p>)}
        </div>
      )}
    </Card>
  )
}

export function ScoreCard({ s }: { s: Signal }) {
  return (
    <Card>
      <CardHeader title={`Scor ${Math.round(s.score)}/100`} sub="Din ce e compus scorul" />
      <ul className="space-y-2 p-4 text-sm">
        {Object.entries(s.breakdown).filter(([k]) => k !== 'sentiment').map(([k, v]) => (
          <li key={k}>
            <div className="flex justify-between text-xs"><span className="text-zinc-400">{BREAKDOWN_LABEL[k] ?? k}</span>
              <span className="num text-zinc-300">{v.toFixed(1)} / {BREAKDOWN_MAX[k]}</span></div>
            <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-zinc-800">
              <div className="h-full rounded-full bg-emerald-400/80" style={{ width: `${(v / (BREAKDOWN_MAX[k] || 1)) * 100}%` }} />
            </div>
          </li>
        ))}
      </ul>
    </Card>
  )
}

export function PlanCard({ s }: { s: Signal }) {
  const risk = s.entry - s.stop
  return (
    <Card>
      <CardHeader title="Plan de trade"
        right={<Badge tone="blue">{s.entry_type === 'next_open' ? 'La deschidere' : `Buy-stop la ${fmtPrice(s.entry)}`}</Badge>} />
      <div className="grid grid-cols-2 gap-4 p-4 sm:grid-cols-3">
        <Stat label="Intrare" value={fmtPrice(s.entry)} hint={s.entry_type === 'next_open' ? 'estimat, deschiderea următoare' : 'doar dacă prețul urcă la nivel'} />
        <Stat label="Stop" value={<span className="text-rose-400">{fmtPrice(s.stop)}</span>} hint={`risc ${fmtPrice(risk)} / unitate`} />
        <Stat label="Țintă 2R / 3R" value={<span className="text-emerald-400">{fmtPrice(s.target_2r)}</span>} hint={fmtPrice(s.target_3r)} />
        <Stat label="Cantitate" value={fmtQty(s.qty, s.market)} />
        <Stat label="Risc total" value={fmtMoney(s.risk_amount)} />
        <Stat label="Valoare poziție" value={fmtMoney(s.position_value)} />
      </div>
      <p className="border-t border-zinc-800 px-4 py-2 text-xs text-zinc-500">
        Ieșire la stop, la ținta de 2R sau după 20 de zile. Decizia de a intra îți aparține.
      </p>
    </Card>
  )
}

const outcomeTone: Record<string, 'green' | 'red' | 'amber' | 'neutral' | 'blue'> = {
  target: 'green', stop: 'red', expired: 'neutral', open: 'blue', pending: 'amber', not_triggered: 'neutral',
}

export function OutcomeCard({ s }: { s: Signal }) {
  const o = s.outcome
  return (
    <Card>
      <CardHeader title="Rezultat urmărit automat" right={o ? <Badge tone={outcomeTone[o.state]}>{OUTCOME_LABEL[o.state]}</Badge> : undefined} />
      {!o ? (
        <p className="p-4 text-sm text-zinc-500">Semnalele „Nu cumpăra” nu sunt urmărite.</p>
      ) : (
        <div className="grid grid-cols-2 gap-4 p-4 sm:grid-cols-3">
          <Stat label="R realizat" value={fmtR(o.r)} tone={o.r == null ? undefined : o.r > 0 ? 'green' : 'red'} />
          <Stat label="Intrare" value={fmtPrice(o.entry_price)} hint={fmtDate(o.entry_date)} />
          <Stat label="Ieșire" value={fmtPrice(o.exit_price)} hint={fmtDate(o.exit_date)} />
          <Stat label="Max favorabil (MFE)" value={fmtR(o.mfe_r)} />
          <Stat label="Max advers (MAE)" value={fmtR(o.mae_r)} />
          <Stat label="Zile ținute" value={o.bars_held ?? 0} />
        </div>
      )}
    </Card>
  )
}
