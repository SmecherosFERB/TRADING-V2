import type { Market, RunsInfo } from './types'

/** True when something needs a look: a market's latest run failed, or a data source is failing. */
export function needsAttention(info: RunsInfo | undefined): boolean {
  if (!info) return false
  const lastFailed = (['stocks', 'crypto'] as Market[]).some((m) => info.runs.find((r) => r.market === m)?.status === 'failed')
  return lastFailed || info.sources.some((s) => !s.ok)
}
