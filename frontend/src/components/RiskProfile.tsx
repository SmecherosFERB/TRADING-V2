import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import clsx from 'clsx'
import { motion } from 'motion/react'
import { getAdminSettings, getSettings, putAdminSettings, putSettings } from '../lib/api'
import { useToast } from './Toast'
import { Card, CardHeader } from './ui'

const PROFILES = [
  { id: 'careful', label: 'Careful', risk: 0.5, open: 4, positions: 6, text: 'Smaller trades, fewer at once. For learning or a nervous market.' },
  { id: 'normal', label: 'Normal', risk: 1, open: 6, positions: 8, text: 'The tested default.' },
  { id: 'bold', label: 'Bold', risk: 1.5, open: 9, positions: 10, text: 'Bigger trades and more of them. Larger swings, both ways.' },
] as const

/** One click sets risk per trade, the open-risk limit and the number of positions. The single numbers stay in Admin. */
export function RiskProfile() {
  const qc = useQueryClient()
  const toast = useToast()
  const settings = useQuery({ queryKey: ['settings'], queryFn: getSettings })
  const admin = useQuery({ queryKey: ['admin-settings'], queryFn: getAdminSettings })
  const val = (k: string) => Number(admin.data?.find((f) => f.key === k)?.value)
  const risk = settings.data?.risk_pct
  const open = val('risk.max_open_risk_pct')
  const positions = val('risk.max_positions')
  const current = PROFILES.find((p) => p.risk === risk && p.open === open && p.positions === positions)
  const apply = useMutation({
    mutationFn: async (p: (typeof PROFILES)[number]) => {
      await putSettings({ risk_pct: p.risk })
      await putAdminSettings({ 'risk.max_open_risk_pct': p.open, 'risk.max_positions': p.positions })
      return p
    },
    onSuccess: (p) => {
      toast(`Risk profile: ${p.label}`)
      for (const k of ['settings', 'admin-settings', 'signals', 'positions']) qc.invalidateQueries({ queryKey: [k] })
    },
    onError: (e) => toast(`Error: ${e.message}`, 'error'),
  })
  if (!settings.data || !admin.data) return null
  return (
    <Card>
      <CardHeader title="Risk profile"
        sub={current ? 'Sets risk per trade, the total open-risk limit and the number of positions together.'
          : `Custom: ${risk}% per trade, ${open}% open risk, up to ${positions} positions (set in Admin → Advanced settings).`} />
      <div role="radiogroup" aria-label="Risk profile" className="grid gap-2 p-4 sm:grid-cols-3">
        {PROFILES.map((p) => {
          const on = current?.id === p.id
          return (
            <button key={p.id} type="button" role="radio" aria-checked={on} disabled={apply.isPending}
              onClick={() => !on && apply.mutate(p)}
              className={clsx('relative rounded-xl border p-3 text-left transition-colors focus-visible:outline-2 focus-visible:outline-emerald-400',
                on ? 'border-emerald-500/50' : 'border-zinc-800 hover:border-zinc-600')}>
              {on && <motion.span layoutId="risk-profile" className="absolute inset-0 rounded-xl bg-emerald-500/10"
                transition={{ type: 'spring', stiffness: 420, damping: 34 }} />}
              <span className="relative block text-sm font-semibold text-zinc-100">{p.label}</span>
              <span className="num relative mt-0.5 block text-xs text-zinc-300">{p.risk}% per trade · {p.open}% open · {p.positions} positions</span>
              <span className="relative mt-1 block text-xs text-zinc-500">{p.text}</span>
            </button>
          )
        })}
      </div>
    </Card>
  )
}
