import { Link } from 'react-router'
import { BellRing } from 'lucide-react'
import clsx from 'clsx'
import { motion } from 'motion/react'
import type { Position } from '../lib/types'
import { Card, CardHeader } from './ui'

/** Undismissed alerts of open positions, SELL first. Renders nothing when there is nothing to do. */
export function ActionNeededCard({ positions }: { positions: Position[] }) {
  const items = positions.flatMap((p) => p.alerts.map((a) => ({ p, a })))
    .sort((x, y) => (x.a.level === y.a.level ? 0 : x.a.level === 'sell' ? -1 : 1))
  if (!items.length) return null
  return (
    <motion.div initial={{ opacity: 0, y: -10 }} animate={{ opacity: 1, y: 0 }} transition={{ type: 'spring', stiffness: 300, damping: 26 }}>
    <Card className="border-rose-500/30 shadow-[0_0_0_1px_rgb(251_113_133/0.08),0_10px_40px_-20px_rgb(251_113_133/0.5)]">
      <CardHeader title={<span className="inline-flex items-center gap-2">
        <motion.span animate={{ rotate: [0, -14, 12, -8, 0] }} transition={{ duration: 0.8, delay: 0.4, repeat: 2, repeatDelay: 3 }}>
          <BellRing className="size-4 text-rose-400" />
        </motion.span>Action needed</span>}
        sub="Alerts on positions you hold. Review them on the Positions page." />
      <ul className="divide-y divide-zinc-800/70">
        {items.map(({ p, a }) => (
          <li key={a.id}>
            <Link to="/positions" className="flex items-center gap-3 px-4 py-2.5 text-sm transition hover:bg-zinc-800/40">
              <span className={clsx('size-2 shrink-0 rounded-full', a.level === 'sell' ? 'animate-pulse-dot bg-rose-400 text-rose-400' : 'bg-amber-400')} />
              <span className="w-16 shrink-0 font-semibold text-zinc-100">{p.symbol}</span>
              <span className={clsx(a.level === 'sell' ? 'text-rose-300' : 'text-amber-300')}>{a.text}</span>
            </Link>
          </li>
        ))}
      </ul>
    </Card>
    </motion.div>
  )
}
