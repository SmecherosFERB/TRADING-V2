import { motion } from 'motion/react'
import clsx from 'clsx'
import { fmtPrice, fmtR } from '../lib/format'

/** Stop on the left, target on the right (also for shorts), the entry marked, and today's price sliding into
 *  place. Without a target (trailing exits) the 2R level is used as the right end. */
export function TradePath({ entry, stop, target, last, r, short = false }:
  { entry: number; stop: number; target: number | null; last: number | null; r: number | null; short?: boolean }) {
  const end = target ?? entry + 2 * (entry - stop)
  const span = end - stop || 1
  const at = (x: number) => Math.max(0, Math.min(1, (x - stop) / span)) * 100
  const e = at(entry)
  const now = last == null ? e : at(last)
  const gain = (r ?? 0) >= 0
  const label = `Price ${last == null ? 'unknown' : fmtPrice(last)}: ${fmtR(r)} — between stop ${fmtPrice(stop)} and target ${fmtPrice(end)}`
  return (
    <div role="img" aria-label={label} className="w-full min-w-48 max-w-md select-none">
      <div className="relative h-2 rounded-full bg-gradient-to-r from-rose-500/35 via-zinc-700/60 to-emerald-500/35">
        <div className="absolute inset-y-0 w-px bg-zinc-300/70" style={{ left: `${e}%` }} />
        <motion.div className={clsx('absolute inset-y-0 rounded-full', gain ? 'bg-emerald-400/50' : 'bg-rose-400/50')}
          initial={{ left: `${e}%`, width: 0 }}
          animate={{ left: `${Math.min(e, now)}%`, width: `${Math.abs(now - e)}%` }}
          transition={{ type: 'spring', stiffness: 120, damping: 20 }} />
        <motion.div data-marker className={clsx('absolute top-1/2 size-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2 ring-zinc-950',
          gain ? 'bg-emerald-400' : 'bg-rose-400')}
          initial={{ left: `${e}%` }} animate={{ left: `${now}%` }}
          transition={{ type: 'spring', stiffness: 120, damping: 20 }} />
      </div>
      <div className="relative mt-1 h-4 text-[11px] text-zinc-500">
        <span className="num absolute left-0 text-rose-300/80">stop {fmtPrice(stop)}</span>
        {e > 22 && e < 78 && (
          <span className="num absolute -translate-x-1/2 whitespace-nowrap" style={{ left: `${e}%` }}>{short ? 'short' : 'entry'} {fmtPrice(entry)}</span>
        )}
        <span className="num absolute right-0 text-emerald-300/80">{target == null ? '2R' : 'target'} {fmtPrice(end)}</span>
      </div>
    </div>
  )
}
