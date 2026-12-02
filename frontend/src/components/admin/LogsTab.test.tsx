import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { vi } from 'vitest'
import * as api from '../../lib/api'
import { LogsTab } from './LogsTab'

test('renders rows and expands a traceback', async () => {
  vi.spyOn(api, 'getRuns').mockResolvedValue({ runs: [], running: { stocks: false, crypto: false }, sources: [] })
  vi.spyOn(api, 'getLogs').mockResolvedValue([
    { id: 2, ts: '2026-12-02T08:50:00+00:00', level: 'ERROR', logger: 'app.pipeline', message: 'run failed: boom', market: 'stocks', run_id: 4, traceback: 'Traceback...\nZeroDivisionError' },
    { id: 1, ts: '2026-12-02T08:49:00+00:00', level: 'INFO', logger: 'app.pipeline', message: 'run started', market: 'stocks', run_id: 4, traceback: null },
  ])
  render(<QueryClientProvider client={new QueryClient()}><LogsTab runId={null} onRunId={() => {}} /></QueryClientProvider>)
  expect(await screen.findByText('run failed: boom')).toBeInTheDocument()
  expect(screen.queryByText(/ZeroDivisionError/)).not.toBeInTheDocument()
  await userEvent.click(screen.getByText('run failed: boom'))
  expect(screen.getByText(/ZeroDivisionError/)).toBeInTheDocument()
})

test('export is a plain download link', async () => {
  vi.spyOn(api, 'getRuns').mockResolvedValue({ runs: [], running: { stocks: false, crypto: false }, sources: [] })
  vi.spyOn(api, 'getLogs').mockResolvedValue([])
  render(<QueryClientProvider client={new QueryClient()}><LogsTab runId="4" onRunId={() => {}} /></QueryClientProvider>)
  const link = await screen.findByRole('link', { name: /export/i })
  expect(link).toHaveAttribute('download')
  expect(link.getAttribute('href')).toContain('/api/admin/logs/export')
  expect(link.getAttribute('href')).toContain('run_id=4')
  expect(link.querySelector('button')).toBeNull()
})
