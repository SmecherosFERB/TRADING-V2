import type { Signal } from '../lib/types'
import { fmtPct } from '../lib/format'

export function bestOdds(s: Signal) {
  if (s.odds_used && s.odds_used.win_rate != null) return { odds: s.odds_used, scope: 'used' as const }
  if (s.odds_symbol && !s.odds_symbol.low_sample) return { odds: s.odds_symbol, scope: 'simbol' as const }
  if (s.odds_setup && s.odds_setup.n >= 30) return { odds: s.odds_setup, scope: 'setup' as const }
  return { odds: s.odds_symbol, scope: 'mic' as const }
}

export function OddsSummary({ s }: { s: Signal }) {
  const { odds, scope } = bestOdds(s)
  if (scope === 'mic') return <span className="text-xs text-zinc-500">Small sample ({odds?.n ?? 0})</span>
  return (
    <span className="num">
      {fmtPct(odds.win_rate)} <span className="text-xs text-zinc-500">({scope === 'used' ? 'blended' : `${odds.n}${scope === 'setup' ? ' universe' : ''}`})</span>
    </span>
  )
}
