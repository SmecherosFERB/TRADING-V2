import { Link } from 'react-router'
import { BellRing } from 'lucide-react'
import clsx from 'clsx'
import type { Position } from '../lib/types'
import { Card, CardHeader } from './ui'

/** Undismissed alerts of open positions, SELL first. Renders nothing when there is nothing to do. */
export function ActionNeededCard({ positions }: { positions: Position[] }) {
  const items = positions.flatMap((p) => p.alerts.map((a) => ({ p, a })))
    .sort((x, y) => (x.a.level === y.a.level ? 0 : x.a.level === 'sell' ? -1 : 1))
  if (!items.length) return null
  return (
    <Card className="border-rose-500/30">
      <CardHeader title={<span className="inline-flex items-center gap-2"><BellRing className="size-4 text-rose-400" />Action needed</span>}
        sub="Alerts on positions you hold. Review them on the Positions page." />
      <ul className="divide-y divide-zinc-800/70">
        {items.map(({ p, a }) => (
          <li key={a.id}>
            <Link to="/positions" className="flex items-center gap-3 px-4 py-2.5 text-sm transition hover:bg-zinc-800/40">
              <span className="w-16 shrink-0 font-semibold text-zinc-100">{p.symbol}</span>
              <span className={clsx(a.level === 'sell' ? 'text-rose-300' : 'text-amber-300')}>{a.text}</span>
            </Link>
          </li>
        ))}
      </ul>
    </Card>
  )
}
