import { useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { Check, X } from 'lucide-react'
import { getReadiness } from '../lib/api'
import { Badge, Card, CardHeader } from './ui'

/** Has the app earned real money yet? Fixed criteria, measured from your own paper trading (design 2026-12-23, G8). */
export function ReadinessCard() {
  const q = useQuery({ queryKey: ['readiness'], queryFn: getReadiness })
  const d = q.data
  if (!d) return null
  return (
    <Card>
      <CardHeader title="Go-live checklist"
        sub="Real money only after the app has proven itself on paper, by criteria fixed in advance — and then only an amount you can afford to lose."
        right={<Badge tone={d.ready ? 'green' : 'amber'}>{d.ready ? 'Ready for small real money' : `Keep paper trading: ${d.passed} of ${d.required}`}</Badge>} />
      <ul aria-label="Go-live checks" className="divide-y divide-zinc-800/70">
        {d.items.map((i) => (
          <li key={i.id} className="flex items-start gap-3 px-4 py-2.5">
            {i.ok ? <Check className="mt-0.5 size-4 shrink-0 text-emerald-400" /> : <X className={clsx('mt-0.5 size-4 shrink-0', i.required ? 'text-rose-400' : 'text-zinc-500')} />}
            <div className="min-w-0">
              <div className={clsx('text-sm', i.ok ? 'text-zinc-200' : 'text-zinc-100')}>{i.label}{!i.required && <span className="ml-1.5 text-xs text-zinc-500">(information)</span>}</div>
              <div className="text-xs text-zinc-500">{i.detail}</div>
            </div>
          </li>
        ))}
      </ul>
    </Card>
  )
}
