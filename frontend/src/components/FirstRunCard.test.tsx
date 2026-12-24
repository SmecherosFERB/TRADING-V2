import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { vi } from 'vitest'
import * as api from '../lib/api'
import type { Run, RunsInfo } from '../lib/types'
import { FirstRunCard } from './FirstRunCard'
import { ToastProvider } from './Toast'

const run = (market: 'stocks' | 'crypto', status: Run['status'], summary: Run['summary'] = {}): Run =>
  ({ id: 1, market, status, summary, started_at: '', finished_at: null, session_date: '2026-12-23' })
const show = (r: Partial<RunsInfo>) => render(
  <QueryClientProvider client={new QueryClient()}><ToastProvider>
    <FirstRunCard runs={{ runs: [], running: { stocks: false, crypto: false }, sources: [], ...r }} />
  </ToastProvider></QueryClientProvider>)

test('starts both downloads on a new installation', async () => {
  const start = vi.spyOn(api, 'startRun').mockResolvedValue({ started: true })
  show({})
  await userEvent.click(screen.getByRole('button', { name: 'Download prices' }))
  expect(start.mock.calls.map((c) => c[0])).toEqual(['stocks', 'crypto'])
})

test('says how far each download is', () => {
  show({ running: { stocks: true, crypto: false }, progress: { stocks: { done: 150, total: 600 } }, runs: [run('stocks', 'running'), run('crypto', 'ok')] })
  expect(screen.getByText('150 of 600')).toBeInTheDocument()
  expect(screen.getByRole('progressbar', { name: /US stocks/ })).toHaveAttribute('aria-valuenow', '25')
  expect(screen.getByText('Ready')).toBeInTheDocument()
  expect(screen.queryByRole('button')).toBeNull()
})

test('a download that failed shows why and can be tried again', () => {
  show({ runs: [run('stocks', 'failed', { error: 'SourceError: no prices could be downloaded: yahoo' }), run('crypto', 'ok')] })
  expect(screen.getByText(/can reach the internet/)).toBeInTheDocument()
  expect(screen.getByText('SourceError: no prices could be downloaded: yahoo')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Download prices' })).toBeEnabled()
})
