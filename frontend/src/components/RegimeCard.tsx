import { useState, type ReactNode } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { ChevronDown } from 'lucide-react'
import clsx from 'clsx'
import type { Market, Regime } from '../lib/types'
import { COMPONENT_LABEL, CONFIDENCE_LABEL, ENTRIES_LABEL, MARKET_LABEL } from '../lib/labels'
import { fmtDate } from '../lib/format'
import { Badge, Card, Skeleton, focusRing } from './ui'
import { ScoreRing, scoreColor } from './ScoreRing'

const entriesTone = { yes: 'green', reduced: 'amber', no: 'red' } as const

/** `extra`: more for this market (e.g. the crypto core trend, a pause notice), shown only under Details;
 *  `attention` puts a dot on the Details button so it isn't missed. */
export function RegimeCard({ market, regime, loading, extra, attention }:
  { market: Market; regime: Regime | null | undefined; loading?: boolean; extra?: ReactNode; attention?: boolean }) {
  const [open, setOpen] = useState(false)
  if (loading) return <Card className="p-4"><Skeleton className="h-20" /></Card>
  if (!regime)
    return (
      <Card className="p-4">
        <div className="text-xs font-medium text-zinc-400">{MARKET_LABEL[market]}</div>
        <div className="mt-2 text-sm text-zinc-400">No analysis yet. Start a run.</div>
      </Card>
    )
  return (
    <Card>
      <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open}
        aria-label={`${MARKET_LABEL[market]} regime: ${regime.zone}, score ${Math.round(regime.score)} — ${open ? 'hide' : 'show'} details`}
        className={clsx('flex w-full items-center gap-3 rounded-2xl p-4 sm:gap-4 text-left transition hover:bg-zinc-800/30', focusRing)}>
        <ScoreRing score={regime.score} />
        <span className="block min-w-0 flex-1">
          <span className="flex flex-wrap items-center gap-x-2">
            <span className="whitespace-nowrap text-xs font-medium text-zinc-300">{MARKET_LABEL[market]}</span>
            <span className="whitespace-nowrap text-xs text-zinc-500">· {fmtDate(regime.as_of)}</span>
          </span>
          <span className="mt-0.5 block text-xl font-semibold" style={{ color: scoreColor(regime.score) }}>{regime.zone}</span>
          <span className="mt-1 flex flex-wrap items-center gap-2 text-xs text-zinc-400">
            <span>Max exposure <span className="num font-medium text-zinc-200">{Math.round(regime.exposure_ceiling)}%</span></span>
            <Badge tone={entriesTone[regime.entries]}>{ENTRIES_LABEL[regime.entries]}</Badge>
            <span className={clsx(regime.confidence === 'low' && 'text-amber-400')}>{CONFIDENCE_LABEL[regime.confidence]}</span>
          </span>
        </span>
        <span className="inline-flex shrink-0 items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-zinc-400 ring-1 ring-zinc-800">
          {attention && !open && <span aria-hidden className="size-1.5 rounded-full bg-amber-400 animate-pulse-dot text-amber-400" />}
          <span className="max-[359px]:hidden">{open ? 'Hide' : 'Details'}</span><ChevronDown className={clsx('size-3.5 transition', open && 'rotate-180')} />
        </span>
      </button>
      {open && (
        <ul className="divide-y divide-zinc-800/70 border-t border-zinc-800 px-4 text-sm">
          {Object.entries(regime.components).map(([k, c]) => (
            <li key={k} className="flex items-center gap-3 py-2">
              <div className="w-40 shrink-0 text-zinc-300">{COMPONENT_LABEL[k] ?? k}</div>
              <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-zinc-800">
                {c.score !== null && (
                  <div className="h-full rounded-full" style={{ width: `${c.score}%`, background: scoreColor(c.score) }} />
                )}
              </div>
              <div className="num w-10 text-right text-zinc-400">{c.score === null ? '—' : Math.round(c.score)}</div>
              <div className="hidden w-72 truncate text-xs text-zinc-500 md:block" title={c.detail}>{c.detail}</div>
            </li>
          ))}
        </ul>
      )}
      <AnimatePresence initial={false}>
        {open && extra && (
          <motion.div key="extra" initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0 }}
            transition={{ duration: 0.25, ease: 'easeOut' }} className="overflow-hidden">
            <div className="space-y-4 border-t border-zinc-800 p-4">{extra}</div>
          </motion.div>
        )}
      </AnimatePresence>
    </Card>
  )
}
