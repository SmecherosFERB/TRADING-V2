import clsx from 'clsx'
import { CalendarClock, ExternalLink } from 'lucide-react'
import type { Market, SignalContext } from '../lib/types'
import { fmtDate, fmtPct } from '../lib/format'
import { Badge, Card, CardHeader } from './ui'

const VETO_TAGS = new Set(['dilution', 'investigation', 'hack', 'delisting'])
const LABEL: Record<string, { text: string; tone: 'red' | 'amber' | 'neutral' }> = {
  crowded: { text: 'Crowded', tone: 'red' },
  bearish: { text: 'Bearish', tone: 'amber' },
  neutral: { text: 'Neutral', tone: 'neutral' },
  'too few messages': { text: 'Too few messages', tone: 'neutral' },
  unavailable: { text: 'Unavailable', tone: 'neutral' },
}

function ago(iso: string) {
  const h = (Date.now() - Date.parse(iso)) / 3_600_000
  if (h < 1) return 'just now'
  if (h < 24) return `${Math.round(h)}h ago`
  return `${Math.round(h / 24)}d ago`
}

export function NewsCard({ context, market }: { context: SignalContext | null; market: Market }) {
  if (!context)
    return (
      <Card>
        <CardHeader title="News & sentiment" />
        <p className="p-4 text-sm text-zinc-500">No context recorded for this signal</p>
      </Card>
    )
  const s = context.sentiment
  const label = LABEL[s?.label ?? 'unavailable'] ?? LABEL.unavailable
  const soon = context.earnings_in_days != null && context.earnings_in_days >= 0 && context.earnings_in_days <= 5
  const earningsDown = context.unavailable.includes('earnings')
  return (
    <Card>
      <CardHeader title="News & sentiment" right={context.vetoed ? <Badge tone="red">Vetoed</Badge> : undefined} />
      <div className="space-y-4 p-4">
        {market === 'stocks' && (
          <div className={clsx('flex items-center gap-2 text-sm', soon ? 'text-amber-300' : 'text-zinc-400')}>
            <CalendarClock className="size-4" />
            {context.earnings_date
              ? <span>Earnings {fmtDate(context.earnings_date)}{context.earnings_in_days === 0 ? ' · today' : context.earnings_in_days != null && context.earnings_in_days > 0 ? ` · in ${context.earnings_in_days} trading days` : ''}</span>
              : <span>{earningsDown ? 'Earnings date unavailable' : 'No upcoming earnings found'}</span>}
          </div>
        )}
        <div>
          <div className="mb-1 flex items-center justify-between text-xs text-zinc-400">
            <span>StockTwits sentiment{s ? ` · ${s.tagged} tagged messages` : ''}</span>
            <Badge tone={label.tone}>{label.text}</Badge>
          </div>
          {s && s.bullish_pct != null && (
            <div className="flex h-2 overflow-hidden rounded-full bg-zinc-800" title={`${fmtPct(s.bullish_pct)} bullish`}>
              <div className="bg-emerald-400/80" style={{ width: `${s.bullish_pct * 100}%` }} />
              <div className="bg-rose-400/80" style={{ width: `${(1 - s.bullish_pct) * 100}%` }} />
            </div>
          )}
          {s && s.bullish_pct != null && (
            <div className="mt-1 flex justify-between text-[11px] text-zinc-500">
              <span>{fmtPct(s.bullish_pct)} bullish</span>
              {s.msgs_per_hour != null && <span>{s.msgs_per_hour.toFixed(1)} msgs/h{s.baseline ? ` (normal ${s.baseline.toFixed(1)})` : ''}</span>}
            </div>
          )}
        </div>
        {context.filings && context.filings.length > 0 && (
          <div>
            <div className="mb-1.5 text-xs font-medium text-zinc-400">SEC filings</div>
            <ul className="space-y-1 text-xs">
              {context.filings.slice(0, 6).map((f, i) => {
                const base = f.form.replace(/\/A$/, '')
                const offering = base === '424B4' || base === '424B5'
                const shelf = context.shelf?.some((s) => s.form === f.form && s.filed === f.filed)
                return (
                  <li key={i} className="flex items-baseline gap-2">
                    <span className="w-20 shrink-0 text-zinc-500">{fmtDate(f.filed)}</span>
                    <span className={clsx('font-medium', offering ? 'text-rose-300' : shelf ? 'text-amber-300' : 'text-zinc-300')}>{f.form}</span>
                    {offering && <span className="text-zinc-400">share offering</span>}
                    {shelf && <span className="text-zinc-400">shelf — can sell new shares</span>}
                  </li>
                )
              })}
            </ul>
          </div>
        )}
        {context.news.length > 0 ? (
          <ul className="space-y-2">
            {context.news.map((n) => (
              <li key={n.link + n.title} className="wrap-anywhere text-sm">
                <a href={n.link} target="_blank" rel="noreferrer" className="group inline-flex items-start gap-1 text-zinc-200 hover:text-accent">
                  <span>{n.title}</span><ExternalLink className="mt-1 size-3 shrink-0 opacity-0 group-hover:opacity-100" />
                </a>
                <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[11px] text-zinc-500">
                  <span>{n.source} · {ago(n.published)}</span>
                  {n.tags.map((t) => (
                    <span key={t} className={clsx('rounded px-1.5 py-0.5', VETO_TAGS.has(t) ? 'bg-rose-500/15 text-rose-300' : 'bg-zinc-800 text-zinc-300')}>{t}</span>
                  ))}
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-zinc-500">No recent headlines.</p>
        )}
        {context.unavailable.length > 0 && (
          <p className="text-xs text-amber-300/80">Data unavailable from: {context.unavailable.join(', ')}. No veto was applied for missing data.</p>
        )}
      </div>
    </Card>
  )
}
