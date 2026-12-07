import type { Signal } from './types'
import { actionOf } from '../components/ActionBadge'

/** A symbol can trigger several setups on the same day (e.g. VCP and Pullback). The list shows it once: the setup
 *  with the strongest action leads (then the higher score), the others are listed inside the row. */
export type SignalRow = Signal & { others: Signal[] }

const RANK = ['buy', 'short', 'buy_half', 'short_half', 'wait', 'skip', 'expired']
const rank = (s: Signal) => { const i = RANK.indexOf(actionOf(s)); return i < 0 ? RANK.length : i }

export function groupBySymbol(signals: Signal[]): SignalRow[] {
  const groups = new Map<string, Signal[]>()
  for (const s of signals) {
    const k = `${s.market}|${s.symbol}`
    groups.set(k, [...(groups.get(k) ?? []), s])
  }
  return [...groups.values()].map((g) => {
    const [lead, ...others] = [...g].sort((a, b) => rank(a) - rank(b) || b.score - a.score)
    return { ...lead, others }
  })
}
