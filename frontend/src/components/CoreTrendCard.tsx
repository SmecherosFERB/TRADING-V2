import { useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { motion } from 'motion/react'
import { getCoreTrend } from '../lib/api'
import type { CoreTrendCoin } from '../lib/types'
import { fmtMoney, fmtQty } from '../lib/format'
import { Card, CardHeader } from './ui'

const pct = (x: number | null) => `${Math.round((x ?? 0) * 100)}%`
const signed = (x: number) => `${x >= 0 ? '+' : '−'}${Math.abs(x * 100).toFixed(1)}%`

function line(c: CoreTrendCoin) {
  if (!c.weight) return `${c.symbol}: cash (trend down on all ${c.votes.length} horizons)`  // weight 0 ⇔ no up vote
  return `${c.symbol}: hold ${fmtMoney(c.amount)} (${fmtQty(c.qty, 'crypto')} ${c.symbol}) — ${pct(c.weight)} of the core budget`
}

function change(c: CoreTrendCoin, band: number) {
  if (c.prev_weight == null || c.weight == null || Math.abs(c.weight - c.prev_weight) < band) return null
  const up = c.weight > c.prev_weight
  return `${up ? 'BUY' : 'SELL'} — target ${up ? 'rose' : 'fell'} from ${pct(c.prev_weight)} to ${pct(c.weight)} of the core budget`
}

/** BTC/ETH held while their own trend is up (20/60/125-day votes), cash otherwise, sized by volatility. */
export function CoreTrendCard({ bare = false }: { bare?: boolean }) {
  const q = useQuery({ queryKey: ['core-trend'], queryFn: getCoreTrend })
  const d = q.data
  if (!d || !d.available || d.budget_pct <= 0) return null
  const r = d.research
  const Frame = bare ? 'section' : Card
  return (
    <Frame aria-label={bare ? 'Crypto core trend' : undefined} className={bare ? 'rounded-xl border border-zinc-800 bg-zinc-950/40' : undefined}>
      <CardHeader title="Crypto core trend"
        sub={`${d.budget_pct}% of capital (${fmtMoney(d.budget)}): in BTC/ETH while their trend is up, cash when it turns down. Adjust when your holding is more than ${pct(d.band)} of the budget off target.`} />
      <ul className="space-y-3 px-4 pb-3 text-sm">
        {d.coins.map((c, ci) => {
          const ch = change(c, d.band)
          return (
            <li key={c.symbol} className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium text-zinc-100">{line(c)}</span>
                <span className="flex gap-1" aria-label={`Trend votes for ${c.symbol}`}>
                  {c.votes.map((v, i) => (
                    <motion.span key={i} title={`${c.horizons[i]}-day trend ${v ? 'up' : 'down'}`}
                      initial={{ opacity: 0, y: v ? 6 : -6 }} animate={{ opacity: 1, y: 0 }}
                      transition={{ delay: 0.25 + ci * 0.35 + i * 0.12, type: 'spring', stiffness: 420, damping: 22 }}
                      className={clsx('rounded px-1.5 py-0.5 text-[11px] ring-1 ring-inset', v ? 'bg-emerald-500/10 text-emerald-300 ring-emerald-500/30' : 'bg-zinc-800 text-zinc-400 ring-zinc-700')}>
                      {c.horizons[i]}d {v ? '▲' : '▼'}
                    </motion.span>
                  ))}
                </span>
                {c.vol != null && <span className="text-xs text-zinc-500">volatility {pct(c.vol)}/yr</span>}
              </div>
              {ch && <div className={clsx('text-xs font-medium', ch.startsWith('BUY') ? 'text-emerald-300' : 'text-rose-300')}>{ch}</div>}
            </li>
          )
        })}
      </ul>
      <p className="border-t border-zinc-800/80 px-4 py-2 text-xs text-zinc-500">
        Tested 2017–2026 with costs: {signed(r.cagr_trend)}/yr, {Math.round(r.max_dd_trend * 100).toString().replace('-', '−')}% worst drop · buy & hold {signed(r.cagr_hold)}/yr, {Math.round(r.max_dd_hold * 100).toString().replace('-', '−')}%.
        Last 3 years: {signed(r.recent_cagr_trend)}/yr vs {signed(r.recent_cagr_hold)}/yr. Past results, not a promise.
        {r.robust != null && (
          <span className={clsx('mt-1 block', r.robust ? 'text-emerald-300/80' : 'text-amber-300/90')}>
            Robustness check: {r.robust ? 'robust' : 'fragile'} — held up in {pct(r.pass_share ?? 0)} of nearby settings
            {r.robust ? ' and' : ', but'} beat holding in {r.robust ? '' : 'only '}{pct(r.boot_share ?? 0)} of reshuffled histories.
            {!r.robust && ' Its sure benefit is smaller drops, not higher returns.'}
          </span>
        )}
      </p>
    </Frame>
  )
}
