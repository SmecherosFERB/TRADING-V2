import { Check, X } from 'lucide-react'
import type { Signal } from '../lib/types'
import { BREAKDOWN_LABEL, BREAKDOWN_MAX, CHECK_LABEL, OUTCOME_LABEL } from '../lib/labels'
import { fmtDate, fmtPrice, fmtR } from '../lib/format'
import { Badge, Card, CardHeader, Stat } from './ui'

export function ChecklistCard({ s }: { s: Signal }) {
  return (
    <Card>
      <CardHeader title="Why this signal" />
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
  const max = s.score_max ?? BREAKDOWN_MAX
  return (
    <Card>
      <CardHeader title={`Score ${Math.round(s.score)}/100`} sub="What the score is made of" />
      <ul className="space-y-2 p-4 text-sm">
        {Object.entries(s.breakdown).filter(([k, v]) => k !== 'sentiment' && (max[k] !== 0 || v !== 0)).map(([k, v]) => (
          <li key={k}>
            <div className="flex justify-between text-xs"><span className="text-zinc-400">{BREAKDOWN_LABEL[k] ?? k}</span>
              <span className="num text-zinc-300">{v.toFixed(1)} / {max[k] || '—'}</span></div>
            <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-zinc-800">
              <div className="h-full rounded-full bg-emerald-400/80" style={{ width: `${max[k] ? Math.min(100, (v / max[k]) * 100) : 0}%` }} />
            </div>
          </li>
        ))}
      </ul>
    </Card>
  )
}

const outcomeTone: Record<string, 'green' | 'red' | 'amber' | 'neutral' | 'blue'> = {
  target: 'green', stop: 'red', expired: 'neutral', open: 'blue', pending: 'amber', not_triggered: 'neutral', trail: 'green',
}

export function OutcomeCard({ s }: { s: Signal }) {
  const o = s.outcome
  return (
    <Card>
      <CardHeader title="Tracked outcome" right={o ? <Badge tone={outcomeTone[o.state]}>{OUTCOME_LABEL[o.state]}</Badge> : undefined} />
      {!o ? (
        <p className="p-4 text-sm text-zinc-500">“No buy” signals are not tracked.</p>
      ) : (
        <div className="grid grid-cols-2 gap-4 p-4 sm:grid-cols-3">
          <Stat label="Realized R" value={fmtR(o.r)} tone={o.r == null ? undefined : o.r > 0 ? 'green' : 'red'} />
          <Stat label="Entry" value={fmtPrice(o.entry_price)} hint={fmtDate(o.entry_date)} />
          <Stat label="Exit" value={fmtPrice(o.exit_price)} hint={fmtDate(o.exit_date)} />
          <Stat label="Max favorable (MFE)" value={fmtR(o.mfe_r)} />
          <Stat label="Max adverse (MAE)" value={fmtR(o.mae_r)} />
          <Stat label="Days held" value={o.bars_held ?? 0} />
        </div>
      )}
    </Card>
  )
}
