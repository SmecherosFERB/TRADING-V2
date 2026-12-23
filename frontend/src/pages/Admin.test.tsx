import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { afterEach, vi } from 'vitest'
import * as api from '../lib/api'
import { ToastProvider } from '../components/Toast'
import Admin from './Admin'

vi.mock('../components/admin/StrategiesTab', () => ({ StrategiesTab: () => <div>strategies body</div> }))
vi.mock('../components/admin/SettingsTab', () => ({
  SettingsTab: ({ only, exclude }: { only?: string[]; exclude?: string[] }) => <div>settings body {only?.join() ?? ''}{exclude ? ` without ${exclude.join()}` : ''}</div>,
}))
vi.mock('../components/admin/AlpacaTab', () => ({ AlpacaTab: () => <div>alpaca body</div> }))
vi.mock('../components/admin/AlertsCard', () => ({ AlertsCard: () => <div>alerts body</div> }))
vi.mock('../components/admin/HealthTab', () => ({ HealthTab: ({ runId }: { runId: string | null }) => <div>health body {runId ?? ''}</div> }))
vi.mock('./Settings', () => ({ default: () => <div>account body</div> }))

function Where() { const l = useLocation(); return <div data-testid="where">{l.search}</div> }

function show(url: string, failing = false) {
  vi.spyOn(api, 'getRuns').mockResolvedValue({ runs: [], running: { stocks: false, crypto: false },
    sources: failing ? [{ name: 'yahoo', ok: false, last_success: null, last_error: 'boom' }] : [] } as never)
  render(<QueryClientProvider client={new QueryClient()}><ToastProvider><MemoryRouter initialEntries={[url]}>
    <Routes><Route path="/admin" element={<><Admin /><Where /></>} /></Routes></MemoryRouter></ToastProvider></QueryClientProvider>)
}

afterEach(() => vi.restoreAllMocks())

test('five sections instead of nine tabs, each with a title and a one-line purpose', async () => {
  show('/admin')
  const nav = screen.getByRole('navigation', { name: 'Admin sections' })
  expect(within(nav).getAllByRole('button').map((b) => b.textContent)).toEqual(['Account', 'Strategies', 'Settings', 'Connections', 'Health'])
  expect(within(nav).getByRole('button', { name: 'Account' })).toHaveAttribute('aria-current', 'page')
  expect(screen.getByText('account body')).toBeInTheDocument()
  await userEvent.click(within(nav).getByRole('button', { name: 'Connections' }))
  expect(screen.getByRole('heading', { level: 2, name: 'Connections' })).toBeInTheDocument()
  expect(screen.getByText('alpaca body')).toBeInTheDocument()
  expect(screen.getByText('settings body Integrations')).toBeInTheDocument()
  expect(screen.getByTestId('where')).toHaveTextContent('?tab=connections')
  await userEvent.click(within(nav).getByRole('button', { name: 'Settings' }))
  expect(screen.getByText('settings body without Integrations')).toBeInTheDocument()
})

test('old tab links still land in the right section', () => {
  show('/admin?tab=logs&run=12')
  expect(screen.getByRole('button', { name: 'Health' })).toHaveAttribute('aria-current', 'page')
  expect(screen.getByText('health body 12')).toBeInTheDocument()
})

test('Health shows a dot when something needs a look', async () => {
  show('/admin', true)
  expect(await screen.findByLabelText('needs attention')).toBeInTheDocument()
})

test('stale price data in the last run lights the Health dot too', async () => {
  vi.spyOn(api, 'getRuns').mockResolvedValue({ running: { stocks: false, crypto: false }, sources: [],
    runs: [{ id: 3, market: 'stocks', status: 'ok', started_at: '2026-12-22T21:00:00Z', finished_at: null, session_date: '2026-12-22',
      summary: { stale_data: 'newest SPY bar is from 2026-12-15 (5 sessions behind)' } }] } as never)
  render(<QueryClientProvider client={new QueryClient()}><ToastProvider><MemoryRouter initialEntries={['/admin']}>
    <Routes><Route path="/admin" element={<Admin />} /></Routes></MemoryRouter></ToastProvider></QueryClientProvider>)
  expect(await screen.findByLabelText('needs attention')).toBeInTheDocument()
})

test('disputed prices in the last run light the Health dot too', async () => {
  vi.spyOn(api, 'getRuns').mockResolvedValue({ running: { stocks: false, crypto: false }, sources: [],
    runs: [{ id: 4, market: 'crypto', status: 'ok', started_at: '2026-12-22T01:00:00Z', finished_at: null, session_date: '2026-12-22',
      summary: { source_mismatch: ['BTC 2026-12-21: 97000 here vs 94000 elsewhere (+3.19%)'] } }] } as never)
  render(<QueryClientProvider client={new QueryClient()}><ToastProvider><MemoryRouter initialEntries={['/admin']}>
    <Routes><Route path="/admin" element={<Admin />} /></Routes></MemoryRouter></ToastProvider></QueryClientProvider>)
  expect(await screen.findByLabelText('needs attention')).toBeInTheDocument()
})
