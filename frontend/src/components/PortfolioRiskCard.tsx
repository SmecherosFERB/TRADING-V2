import { useQuery } from '@tanstack/react-query'
import { motion } from 'motion/react'
import { Link } from 'react-router'
import { getPortfolioRisk } from '../lib/api'
import { Card, CardHeader } from './ui'

const COLORS = ['var(--color-emerald-400)', 'var(--color-sky-400)', 'var(--color-amber-400)', 'var(--color-violet-400)', 'var(--color-orange-400)', 'var(--color-teal-400)', 'var(--color-pink-400)', 'var(--color-zinc-400)']
const pct = (x: number) => `${Math.round(x * 100)}%`

/** How much the open positions swing together, who carries the risk, and BUYs that would repeat a holding. */
export function PortfolioRiskCard() {
  const q = useQuery({ queryKey: ['positions', 'risk'], queryFn: getPortfolioRisk })  // refreshed with every positions change
  const d = q.data
  if (!d || !d.positions.length) return null
  const shares = d.positions.map((p) => ({ ...p, risk_share: Math.max(0, p.risk_share) }))
  const total = shares.reduce((a, p) => a + p.risk_share, 0) || 1
  const warns = d.candidates.filter((c) => c.warn)
  return (
    <Card>
      <CardHeader title="Portfolio risk"
        sub={<>Your positions together swing about {d.vol_pct.toFixed(1)}% of your capital a year
          {d.vol_with_buys_pct > d.vol_pct + 0.05 && <> ({d.vol_with_buys_pct.toFixed(1)}% with today's BUYs)</>}. Based on the last {d.days} trading days.</>} />
      <div className="space-y-3 p-4">
        <div role="img" aria-label={`Share of portfolio risk: ${shares.map((p) => `${p.symbol} ${pct(p.risk_share / total)}`).join(', ')}`}
          className="flex h-3 overflow-hidden rounded-full bg-zinc-800">
          {shares.map((p, i) => (
            <motion.div key={p.symbol} initial={{ width: 0 }} animate={{ width: `${(p.risk_share / total) * 100}%` }}
              transition={{ duration: 0.8, delay: i * 0.08, ease: [0.22, 1, 0.36, 1] }}
              style={{ background: COLORS[i % COLORS.length] }} />
          ))}
        </div>
        <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-zinc-400" aria-hidden>
          {shares.map((p, i) => (
            <li key={p.symbol} className="inline-flex items-center gap-1.5">
              <span className="size-2 rounded-full" style={{ background: COLORS[i % COLORS.length] }} />
              <span className="text-zinc-200">{p.symbol}</span> {pct(p.risk_share / total)} of the risk
            </li>
          ))}
        </ul>
        {warns.length > 0 && (
          <ul className="space-y-1">
            {warns.map((c) => (
              <li key={c.symbol} className="rounded-lg bg-amber-500/10 px-3 py-2 text-sm text-amber-200 ring-1 ring-inset ring-amber-500/30">
                {c.signal_id ? <Link to={`/signal/${c.signal_id}`} className="font-medium underline-offset-2 hover:underline">{c.symbol}</Link> : c.symbol}
                {` moves with ${c.with} (correlation ${c.corr.toFixed(2)}): buying it adds to the same bet.`}
              </li>
            ))}
          </ul>
        )}
        {d.missing.length > 0 && <p className="text-xs text-zinc-500">Not enough price history yet for {d.missing.join(', ')}.</p>}
      </div>
    </Card>
  )
}
