import { Check, X } from 'lucide-react'
import type { Signal } from '../lib/types'
import { BREAKDOWN_LABEL, BREAKDOWN_MAX, CHECK_LABEL, OUTCOME_LABEL } from '../lib/labels'
import { fmtDate, fmtMoney, fmtPrice, fmtQty, fmtR } from '../lib/format'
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

const EXIT_TEXT: Record<string, string> = {
  fixed: 'Exit at the stop, at the 2R target or after 20 days.',
  partial_trail: 'Exit: sell half at the 2R target and move the stop to entry; sell the rest on a close through EMA20 (max 40 days).',
  trail_ema20: 'Exit at the stop or on a close through EMA20 (max 40 days).',
  chandelier: 'Exit on a trailing stop 3 ATR from the best price (max 40 days).',
}

export function PlanCard({ s }: { s: Signal }) {
  const short = s.direction === 'short'
  const risk = Math.abs(s.entry - s.stop)
  return (
    <Card>
      <CardHeader title="Trade plan"
        right={<Badge tone="blue">{s.entry_type === 'next_open' ? (short ? 'Short at the open' : 'At the open') : `${short ? 'Sell stop' : 'Buy stop'} at ${fmtPrice(s.entry)}`}</Badge>} />
      <div className="grid grid-cols-2 gap-4 p-4 sm:grid-cols-3">
        <Stat label="Entry" value={fmtPrice(s.entry)} hint={s.entry_type === 'next_open' ? 'estimated, next open' : short ? 'only if price falls to this level' : 'only if price rises to this level'} />
        <Stat label="Stop" value={<span className="text-rose-400">{fmtPrice(s.stop)}</span>} hint={`risk ${fmtPrice(risk)} / unit`} />
        <Stat label="Target 2R / 3R" value={<span className="text-emerald-400">{fmtPrice(s.target_2r)}</span>} hint={fmtPrice(s.target_3r)} />
        <Stat label="Quantity" value={fmtQty(s.qty, s.market)} />
        <Stat label="Total risk" value={fmtMoney(s.risk_amount)} />
        <Stat label="Position value" value={fmtMoney(s.position_value)} />
      </div>
      <div className="space-y-1 border-t border-zinc-800 px-4 py-2 text-xs text-zinc-500">
        {s.sizing && (
          <p>Sized on signal date with capital {fmtMoney(s.sizing.capital)}, risk {s.sizing.risk_pct}%
            {s.sizing.effective_risk_pct !== s.sizing.risk_pct ? ` (effective ${s.sizing.effective_risk_pct}% — reduced regime)` : ''}.</p>
        )}
        {s.plan_now && s.plan_now.qty !== s.qty && (
          <p className="text-amber-300">With your current settings: {fmtQty(s.plan_now.qty, s.market)} units, risk {fmtMoney(s.plan_now.risk_amount)}, value {fmtMoney(s.plan_now.position_value)}.</p>
        )}
        <p>{EXIT_TEXT[s.exit_mode ?? 'fixed'] ?? EXIT_TEXT.fixed} The decision to enter is yours.</p>
      </div>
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
