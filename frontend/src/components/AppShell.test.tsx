import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'
import * as api from '../lib/api'
import { AppShell } from './AppShell'
import { ToastProvider } from './Toast'

test('mobile bottom navigation and running status', async () => {
  vi.spyOn(api, 'getHealth').mockResolvedValue({ ok: true, demo: false })
  vi.spyOn(api, 'getRuns').mockResolvedValue({ runs: [], running: { stocks: true, crypto: false }, sources: [] })
  render(<QueryClientProvider client={new QueryClient()}><ToastProvider><MemoryRouter><AppShell /></MemoryRouter></ToastProvider></QueryClientProvider>)
  expect(await screen.findByText('Running stocks…')).toBeInTheDocument()
  const mobile = screen.getByRole('navigation', { name: 'Primary mobile' })
  expect(within(mobile).getAllByRole('link')).toHaveLength(6)
  expect(within(mobile).queryByRole('link', { name: /Settings|News/ })).not.toBeInTheDocument()
  expect(within(mobile).getByRole('link', { name: /Stats/ })).toHaveAttribute('href', '/stats')
})


test('the chosen Crypto Pro bot runs in its own frame, started on its page and kept running elsewhere', async () => {
  vi.spyOn(api, 'getHealth').mockResolvedValue({ ok: true, demo: false })
  vi.spyOn(api, 'getRuns').mockResolvedValue({ runs: [], running: { stocks: false, crypto: false }, sources: [] })
  const { unmount } = render(<QueryClientProvider client={new QueryClient()}><ToastProvider><MemoryRouter initialEntries={['/']}><AppShell /></MemoryRouter></ToastProvider></QueryClientProvider>)
  expect(screen.queryByTitle('Crypto Pro app')).not.toBeInTheDocument()       // not loaded until opened
  unmount()
  render(<QueryClientProvider client={new QueryClient()}><ToastProvider><MemoryRouter initialEntries={['/pro?bot=gold-1a2b']}><AppShell /></MemoryRouter></ToastProvider></QueryClientProvider>)
  const frame = screen.getByTitle('Crypto Pro app')
  expect(frame).toHaveAttribute('src', '/crypto-pro/index.html?bot=gold-1a2b')     // the bot chosen in Crypto Pro
  await userEvent.click(screen.getAllByRole('link', { name: /Today/ })[0])
  expect(screen.getByTitle('Crypto Pro app')).toHaveClass('hidden')           // still mounted, just hidden
})


test('Crypto Pro switched off in Admin: no menu link and its app is not loaded', async () => {
  vi.spyOn(api, 'getHealth').mockResolvedValue({ ok: true, demo: false })
  vi.spyOn(api, 'getRuns').mockResolvedValue({ runs: [], running: { stocks: false, crypto: false }, sources: [] })
  vi.spyOn(api, 'getProEnabled').mockResolvedValue({ enabled: false })
  render(<QueryClientProvider client={new QueryClient()}><ToastProvider><MemoryRouter initialEntries={['/pro?bot=b1']}><AppShell /></MemoryRouter></ToastProvider></QueryClientProvider>)
  const mobile = screen.getByRole('navigation', { name: 'Primary mobile' })
  await vi.waitFor(() => expect(within(mobile).getAllByRole('link')).toHaveLength(5))
  expect(screen.queryByRole('link', { name: /Crypto Pro/ })).not.toBeInTheDocument()
  expect(screen.queryByTitle('Crypto Pro app')).not.toBeInTheDocument()
})


test('a run that ends while the page is open brings its new signals and trades', async () => {
  vi.spyOn(api, 'getHealth').mockResolvedValue({ ok: true, demo: false })
  const run = (id: number, status: 'ok' | 'running') => ({ id, market: 'stocks' as const, status, summary: {}, started_at: '', finished_at: null, session_date: '2026-12-23' })
  const idle = { stocks: false, crypto: false }
  const runs = vi.spyOn(api, 'getRuns').mockResolvedValue({ runs: [run(2, 'running'), run(1, 'ok')], running: { ...idle, stocks: true }, sources: [] })
  const qc = new QueryClient()
  qc.setQueryData(['signals'], [])
  render(<QueryClientProvider client={qc}><ToastProvider><MemoryRouter><AppShell /></MemoryRouter></ToastProvider></QueryClientProvider>)
  await screen.findByText('Running stocks…')
  expect(qc.getQueryState(['signals'])?.isInvalidated).toBe(false)
  runs.mockResolvedValue({ runs: [run(2, 'ok'), run(1, 'ok')], running: idle, sources: [] })
  await qc.refetchQueries({ queryKey: ['runs'] })
  await vi.waitFor(() => expect(qc.getQueryState(['signals'])?.isInvalidated).toBe(true))
})
