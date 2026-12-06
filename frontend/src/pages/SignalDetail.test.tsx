import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes } from 'react-router'
import { vi } from 'vitest'
import * as api from '../lib/api'
import type { Signal } from '../lib/types'
import SignalDetail from './SignalDetail'
import { ToastProvider } from '../components/Toast'

vi.mock('../components/PriceChart', () => ({ PriceChart: () => <div /> }))

const sig = {
  id: 7, run_id: 1, market: 'stocks', symbol: 'NVDA', name: 'NVIDIA Corporation', setup: 'vcp', signal_date: '2026-12-01', status: 'watch',
  score: 66, breakdown: { setup: 20 }, entry_type: 'buy_stop', entry: 100, stop: 95, target_2r: 110, target_3r: 115,
  qty: 10, risk_amount: 50, position_value: 1000,
  odds_symbol: { n: 0, win_rate: null, avg_r: null, expectancy: null, low_sample: true, not_triggered: 0, cases: [], mc_target_first: null },
  odds_setup: null, checks: {}, reasons: [], created_at: '', outcome: null, context: null, vetoed: false,
} as unknown as Signal

test('has a Download .md link to the export endpoint', async () => {
  vi.spyOn(api, 'getSignal').mockResolvedValue(sig)
  vi.spyOn(api, 'getBars').mockResolvedValue([])
  vi.spyOn(api, 'getEvents').mockResolvedValue([])
  vi.spyOn(api, 'getPositions').mockResolvedValue({ open: [], closed: [], summary: { n: 0, win_rate: null, avg_r: null, total_pnl: 0 }, risk: { open_risk: 0, open_risk_pct: 0, max_pct: 6, positions: 0, max_positions: 8 } })
  vi.spyOn(api, 'getInsiders').mockResolvedValue({ summary: { buys_3m: 0, sells_3m: 0, buys_12m: 0, sells_12m: 0, net_shares_3m: 0, net_shares_12m: 0 }, trades: [] })
  render(
    <QueryClientProvider client={new QueryClient()}><ToastProvider>
      <MemoryRouter initialEntries={['/signal/7']}>
        <Routes><Route path="/signal/:id" element={<SignalDetail />} /></Routes>
      </MemoryRouter>
    </ToastProvider></QueryClientProvider>,
  )
  const link = await screen.findByRole('link', { name: /Download \.md/ })
  expect(link).toHaveAttribute('download')
  expect(link).toHaveAttribute('href', '/api/signals/7/export.md')
})


test('the full name follows the ticker in small text', async () => {
  vi.spyOn(api, 'getSignal').mockResolvedValue(sig)
  vi.spyOn(api, 'getBars').mockResolvedValue([])
  vi.spyOn(api, 'getEvents').mockResolvedValue([])
  vi.spyOn(api, 'getPositions').mockResolvedValue({ open: [], closed: [], summary: { n: 0, win_rate: null, avg_r: null, total_pnl: 0 }, risk: { open_risk: 0, open_risk_pct: 0, max_pct: 6, positions: 0, max_positions: 8 } })
  vi.spyOn(api, 'getInsiders').mockResolvedValue({ summary: { buys_3m: 0, sells_3m: 0, buys_12m: 0, sells_12m: 0, net_shares_3m: 0, net_shares_12m: 0 }, trades: [] })
  render(<QueryClientProvider client={new QueryClient()}><ToastProvider><MemoryRouter initialEntries={['/signal/7']}>
    <Routes><Route path="/signal/:id" element={<SignalDetail />} /></Routes></MemoryRouter></ToastProvider></QueryClientProvider>)
  const h1 = await screen.findByRole('heading', { level: 1 })
  expect(h1).toHaveTextContent('NVDA(NVIDIA Corporation)')
})
