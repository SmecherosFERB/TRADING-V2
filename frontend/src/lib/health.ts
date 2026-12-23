import type { Market, RunsInfo } from './types'

/** True when something needs a look: a market's latest run failed, or a data source is failing. */
export function needsAttention(info: RunsInfo | undefined): boolean {
  if (!info) return false
  const last = (['stocks', 'crypto'] as Market[]).map((m) => info.runs.find((r) => r.market === m))
  const lastFailed = last.some((r) => r?.status === 'failed')
  const stale = last.some((r) => Boolean(r?.summary?.stale_data || r?.summary?.source_mismatch))   // frozen or disputed prices
  return lastFailed || stale || info.sources.some((s) => !s.ok)
}
