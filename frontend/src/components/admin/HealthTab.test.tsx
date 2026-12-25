import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { afterEach, vi } from 'vitest'
import * as api from '../../lib/api'
import { fmtDateTime } from '../../lib/format'
import { needsAttention } from '../../lib/health'
import { HealthTab } from './HealthTab'

vi.mock('./RunsTab', () => ({ RunsTab: () => null }))
vi.mock('./BackupsCard', () => ({ BackupsCard: () => null }))
vi.mock('./DataQualityTab', () => ({ DataQualityTab: () => null }))
vi.mock('./SystemTab', () => ({ SystemTab: () => null }))
vi.mock('./LogsTab', () => ({ LogsTab: () => null }))
vi.mock('../SourcesCard', () => ({ SourcesCard: () => null }))

afterEach(() => vi.restoreAllMocks())

const run = (id: number, market: string, status: string, session_date: string) => ({ id, market, status, session_date, started_at: `${session_date}T23:00:00Z`, finished_at: null, summary: {} })

function show(runs: unknown[]) {
  vi.spyOn(api, 'getRuns').mockResolvedValue({ runs, sources: [], running: { stocks: false, crypto: false } } as never)
  vi.spyOn(api, 'getSystem').mockResolvedValue({ next_runs: { stocks: '2026-12-28T20:00:00-05:00', crypto: '2026-12-29T00:15:00+00:00', catch_up: null } } as never)
  render(<QueryClientProvider client={new QueryClient()}><HealthTab runId={null} onRunId={() => {}} /></QueryClientProvider>)
}

test('an interrupted repeat of a day that is already in is no failure; a failed new day is', async () => {
  show([run(3, 'stocks', 'failed', '2026-12-24'), run(2, 'crypto', 'failed', '2026-12-24'), run(1, 'stocks', 'ok', '2026-12-24'), run(0, 'crypto', 'ok', '2026-12-23')])
  expect(await screen.findByText('Up to date')).toBeInTheDocument()
  expect(screen.getAllByText('Last run failed')).toHaveLength(1)
})

test('the menu dot follows the same rule', () => {
  const info = (runs: unknown[]) => ({ runs, sources: [], running: { stocks: false, crypto: false } }) as never
  expect(needsAttention(info([run(2, 'stocks', 'failed', '2026-12-24'), run(1, 'stocks', 'ok', '2026-12-24')]))).toBe(false)
  expect(needsAttention(info([run(2, 'stocks', 'failed', '2026-12-24'), run(1, 'stocks', 'ok', '2026-12-23')]))).toBe(true)
})

test('the next run is the earliest in time, whatever its time zone', async () => {
  show([])
  expect(await screen.findByText(fmtDateTime('2026-12-29T00:15:00+00:00'))).toBeInTheDocument()
})
