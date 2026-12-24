import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'
import * as api from '../lib/api'
import Stats from './Stats'

const wrap = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
  <MemoryRouter initialEntries={["/stats?view=signals"]}><Stats /></MemoryRouter></QueryClientProvider>)

test('a failed stats request shows an error instead of loading forever', async () => {
  vi.spyOn(api, 'getStats').mockRejectedValue(new Error('server down'))
  wrap()
  expect(await screen.findByText(/Could not load stats/)).toBeInTheDocument()
})

test('a failed trust check shows an error instead of loading forever', async () => {
  vi.spyOn(api, 'getStats').mockResolvedValue({ overall: { n: 0, win_rate: null, expectancy: null, not_triggered: 0, open: 0 },
    equity: [], by_setup: {}, by_market: {}, by_status: {} } as never)
  vi.spyOn(api, 'getTrackedTrades').mockResolvedValue([])
  vi.spyOn(api, 'getPositions').mockResolvedValue({ open: [], closed: [], summary: { n: 0, win_rate: null, avg_r: null, total_pnl: 0 },
    risk: { open_risk: 0, open_risk_pct: 0, max_pct: 6, positions: 0, max_positions: 8 } })
  vi.spyOn(api, 'getValidation').mockRejectedValue(new Error('nope'))
  wrap()
  expect(await screen.findByText(/Could not load the trust checks/)).toBeInTheDocument()
})
