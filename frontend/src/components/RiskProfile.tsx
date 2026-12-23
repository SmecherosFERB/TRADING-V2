import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import clsx from 'clsx'
import { motion } from 'motion/react'
import { getAdminSettings, putAdminSettings } from '../lib/api'
import { useToast } from './Toast'
import { Card, CardHeader } from './ui'

/** The daily signal strategies; each has its own risk numbers (Admin → Strategies). */
const SIGNAL_STRATEGIES = ['pullback', 'high52', 'momentum_burst'] as const

/** `test`: whole-account backtest 2017-12 → 2026-12, median of 40 random signal orders (scripts/variant_lab.py, 2026-12-23). */
const PROFILES = [
  { id: 'careful', label: 'Careful', risk: 0.15, open: 1.5, positions: 6, test: { year: 17.0, recent: 14.6, drop: 19.3 }, text: 'Smaller trades, fewer at once. Best return for its risk in the backtest.' },
  { id: 'normal', label: 'Normal', risk: 0.25, open: 2.5, positions: 8, test: { year: 17.4, recent: 14.3, drop: 21.5 }, text: 'The default, and what the whole-account test uses.' },
  { id: 'bold', label: 'Bold', risk: 0.4, open: 4, positions: 10, test: { year: 17.5, recent: 14.6, drop: 22.4 }, text: 'Bigger trades and more of them. In the backtest: larger drops, almost no extra profit.' },
] as const

const key = (s: string, k: string) => `strategies.${s}.risk.${k}`

/** One click sets risk per trade, open-risk limit and positions for every signal strategy (each keeps its own). */
export function RiskProfile() {
  const qc = useQueryClient()
  const toast = useToast()
  const admin = useQuery({ queryKey: ['admin-settings'], queryFn: getAdminSettings })
  const val = (k: string) => Number(admin.data?.find((f) => f.key === k)?.value)
  const current = PROFILES.find((p) => SIGNAL_STRATEGIES.every((s) =>
    val(key(s, 'per_trade_pct')) === p.risk && val(key(s, 'max_open_risk_pct')) === p.open && val(key(s, 'max_positions')) === p.positions))
  const apply = useMutation({
    mutationFn: async (p: (typeof PROFILES)[number]) => {
      const patch: Record<string, number> = {}
      for (const s of SIGNAL_STRATEGIES) {
        patch[key(s, 'per_trade_pct')] = p.risk
        patch[key(s, 'max_open_risk_pct')] = p.open
        patch[key(s, 'max_positions')] = p.positions
      }
      await putAdminSettings(patch)
      return p
    },
    onSuccess: (p) => {
      toast(`Risk profile: ${p.label}`)
      for (const k of ['admin-settings', 'signals', 'positions']) qc.invalidateQueries({ queryKey: [k] })
    },
    onError: (e) => toast(`Error: ${e.message}`, 'error'),
  })
  if (!admin.data) return null
  return (
    <Card>
      <CardHeader title="Risk profile"
        sub={current ? 'Sets each signal strategy’s risk per trade, open-risk limit and number of positions (per strategy; they never share a budget).'
          : 'Custom: your signal strategies have their own risk numbers (Admin → Strategies). Pick a profile to set all three at once.'} />
      <div role="radiogroup" aria-label="Risk profile" className="grid gap-2 p-4 sm:grid-cols-3">
        {PROFILES.map((p) => {
          const on = current?.id === p.id
          return (
            <button key={p.id} type="button" role="radio" aria-checked={on} disabled={apply.isPending}
              onClick={() => !on && apply.mutate(p)}
              className={clsx('relative flex flex-col items-start rounded-xl border p-3 text-left transition-colors focus-visible:outline-2 focus-visible:outline-accent',
                on ? 'border-accent/50' : 'border-zinc-800 hover:border-zinc-600')}>
              {on && <motion.span layoutId="risk-profile" className="absolute inset-0 rounded-xl bg-accent/10"
                transition={{ type: 'spring', stiffness: 420, damping: 34 }} />}
              <span className="relative block text-sm font-semibold text-zinc-100">{p.label}</span>
              <span className="num relative mt-0.5 block text-xs text-zinc-300">{p.risk}% per trade · {p.open}% open · {p.positions} positions</span>
              <span className="relative mt-1 block text-xs text-zinc-500">{p.text} Per strategy.</span>
              <span className="num relative mt-2 block text-xs text-zinc-400">
                Backtest: +{p.test.year.toFixed(1)}% a year (last 3 years +{p.test.recent.toFixed(1)}%), worst drop −{p.test.drop.toFixed(1)}%
              </span>
            </button>
          )
        })}
      </div>
      <p className="px-4 pb-4 text-xs text-zinc-500">
        Whole account, middle result of 40 replays, costs included. Past results, not a promise. SPY over the same time: +13.8% a year (last 3 years +17.5%), worst drop −33.7%.
      </p>
    </Card>
  )
}
