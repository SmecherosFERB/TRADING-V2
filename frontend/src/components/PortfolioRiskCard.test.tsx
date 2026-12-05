import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'
import * as api from '../lib/api'
import { PortfolioRiskCard } from './PortfolioRiskCard'

const wrap = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter><PortfolioRiskCard /></MemoryRouter></QueryClientProvider>)

test('shows yearly swing, each position\'s share of the risk and a warning for a BUY that repeats a holding', async () => {
  vi.spyOn(api, 'getPortfolioRisk').mockResolvedValue({ vol_pct: 6.4, vol_with_buys_pct: 8.1, days: 126, missing: [],
    positions: [{ symbol: 'NVDA', weight: 0.2, risk_share: 0.7 }, { symbol: 'XOM', weight: 0.2, risk_share: 0.3 }],
    candidates: [{ signal_id: 9, symbol: 'AMD', with: 'NVDA', corr: 0.86, warn: true }, { signal_id: 10, symbol: 'KO', with: 'XOM', corr: 0.2, warn: false }] })
  wrap()
  expect(await screen.findByText(/swing about 6\.4% of your capital a year/)).toBeInTheDocument()
  expect(screen.getByText(/8\.1% with today's BUYs/)).toBeInTheDocument()
  expect(screen.getByRole('img', { name: 'Share of portfolio risk: NVDA 70%, XOM 30%' })).toBeInTheDocument()
  expect(screen.getByText((_, el) => el?.tagName === 'LI' && el.textContent === 'AMD moves with NVDA (correlation 0.86): buying it adds to the same bet.')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'AMD' })).toHaveAttribute('href', '/signal/9')
  expect(screen.queryByText(/KO moves with/)).not.toBeInTheDocument()
})

test('nothing to show without positions', async () => {
  vi.spyOn(api, 'getPortfolioRisk').mockResolvedValue({ vol_pct: 0, vol_with_buys_pct: 0, days: 0, missing: [], positions: [], candidates: [] })
  const { container } = wrap()
  await new Promise((r) => setTimeout(r, 20))
  expect(container).toBeEmptyDOMElement()
})
