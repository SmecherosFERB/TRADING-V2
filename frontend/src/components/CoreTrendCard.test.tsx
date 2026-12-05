import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { vi } from 'vitest'
import * as api from '../lib/api'
import { CoreTrendCard } from './CoreTrendCard'

const wrap = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><CoreTrendCard /></QueryClientProvider>)
const research = { robust: false, pass_share: 0.78, boot_share: 0.699, cagr_trend: 0.291, cagr_hold: 0.174, max_dd_trend: -0.434, max_dd_hold: -0.873, sharpe_trend: 0.98, sharpe_hold: 0.59, recent_cagr_trend: 0.11, recent_cagr_hold: 0.002 }

test('shows each coin target in money, the votes, and what changed', async () => {
  vi.spyOn(api, 'getCoreTrend').mockResolvedValue({ available: true, budget_pct: 30, budget: 3000, band: 0.1, research, coins: [
    { symbol: 'BTC', as_of: '2026-12-03', close: 52853, votes: [false, false, false], horizons: [20, 60, 125], vol: 0.62, weight: 0, prev_weight: 0.13, amount: 0, qty: 0 },
    { symbol: 'ETH', as_of: '2026-12-03', close: 1800, votes: [true, false, false], horizons: [20, 60, 125], vol: 0.8, weight: 0.1, prev_weight: 0.1, amount: 300, qty: 0.1667 },
  ] })
  wrap()
  expect(await screen.findByText('Crypto core trend')).toBeInTheDocument()
  expect(screen.getByText('BTC: cash (trend down on all 3 horizons)')).toBeInTheDocument()
  expect(screen.getByText(/SELL — target fell from 13% to 0% of the core budget/)).toBeInTheDocument()
  expect(screen.getByText('ETH: hold 300 (0.1667 ETH) — 10% of the core budget')).toBeInTheDocument()
  expect(screen.getByText(/\+29\.1%\/yr, −43% worst drop · buy & hold \+17\.4%\/yr, −87%/)).toBeInTheDocument()
  expect(screen.getByText(/Robustness check: fragile/)).toBeInTheDocument()
  expect(screen.getByText(/held up in 78% of nearby settings, but beat holding in only 70% of reshuffled histories/)).toBeInTheDocument()
})

test('hidden when the budget is 0 or there is no data', async () => {
  vi.spyOn(api, 'getCoreTrend').mockResolvedValue({ available: false, budget_pct: 30, budget: 3000, band: 0.1, research, coins: [] })
  const { container } = wrap()
  await new Promise((r) => setTimeout(r, 20))
  expect(container).toBeEmptyDOMElement()
})
