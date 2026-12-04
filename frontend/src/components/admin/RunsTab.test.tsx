import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { vi } from 'vitest'
import * as api from '../../lib/api'
import { RunsTab } from './RunsTab'

test('a run shows where its bars came from and why symbols were skipped', async () => {
  vi.spyOn(api, 'getRuns').mockResolvedValue({ runs: [{ id: 7, market: 'stocks', session_date: '2026-12-03', status: 'ok',
    started_at: '2026-12-03T21:20:00Z', finished_at: '2026-12-03T21:24:00Z',
    summary: { failed_symbols: ['QQQ'], bars: { sources: { yahoo: 1700, stooq: 95, 'up to date': 3 }, retried: 12, seconds: 212.4,
      skipped: [{ symbol: 'QQQ', reason: 'all sources failed — yahoo: HTTPError 429; stooq: timeout' }] } } }] } as never)
  render(<QueryClientProvider client={new QueryClient()}><RunsTab onLogs={() => {}} /></QueryClientProvider>)
  await userEvent.click(await screen.findByText('#7'))
  expect(screen.getByText('Yahoo 1,700 · Stooq 95 · already up to date 3')).toBeInTheDocument()
  expect(screen.getByText(/12 retried after a pause/)).toBeInTheDocument()
  const skipped = screen.getByRole('table', { name: 'Skipped symbols' })
  expect(within(skipped).getByText('QQQ')).toBeInTheDocument()
  expect(within(skipped).getByText(/all sources failed — yahoo: HTTPError 429/)).toBeInTheDocument()
})

test('says how many more skipped symbols are not listed', async () => {
  vi.spyOn(api, 'getRuns').mockResolvedValue({ runs: [{ id: 8, market: 'stocks', session_date: '2026-12-03', status: 'ok',
    started_at: '2026-12-03T21:20:00Z', finished_at: '2026-12-03T21:24:00Z',
    summary: { failed_symbols: [], bars: { sources: { yahoo: 10 }, retried: 0, seconds: 5, skipped_count: 250, incomplete: true,
      skipped: [{ symbol: 'AAA', reason: 'all sources failed — down' }] } } }] } as never)
  render(<QueryClientProvider client={new QueryClient()}><RunsTab onLogs={() => {}} /></QueryClientProvider>)
  await userEvent.click(await screen.findByText('#8'))
  expect(screen.getByText(/and 249 more/)).toBeInTheDocument()
  expect(screen.getByText(/Many symbols were skipped — the app will try this session again/)).toBeInTheDocument()
})
