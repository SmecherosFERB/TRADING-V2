import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { vi } from 'vitest'
import * as api from '../lib/api'
import { PerformanceCard } from './PerformanceCard'

const wrap = (ui: React.ReactNode) =>
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>{ui}</QueryClientProvider>)

test('shows metrics, the assumption and the report link', async () => {
  vi.spyOn(api, 'getPerformance').mockResolvedValue({ enough: true, n: 12, total_return: 0.034, max_drawdown: -0.021, sharpe: 1.3,
    sortino: 2.1, profit_factor: 1.8, win_streak: 4, loss_streak: 3, best_r: 2.1, worst_r: -1.05,
    monthly: [{ month: '2026-11', ret: 0.012 }, { month: '2026-12', ret: -0.004 }] })
  wrap(<PerformanceCard market="stocks" />)
  expect(await screen.findByText('+3.4%')).toBeInTheDocument()
  expect(screen.getByText('-2.1%')).toBeInTheDocument()
  expect(screen.getByText(/random stocks bought on the same days did about as well/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: /Download full report/ })).toHaveAttribute('href', '/api/stats/report.html?market=stocks')
  expect(screen.getByText('2026-11')).toBeInTheDocument()
})

test('explains when there is not enough data', async () => {
  vi.spyOn(api, 'getPerformance').mockResolvedValue({ enough: false, n: 2 })
  wrap(<PerformanceCard />)
  expect(await screen.findByText(/Needs at least 5 closed signals \(now 2\)/)).toBeInTheDocument()
})

test('a failed request shows an error, not "not enough data"', async () => {
  vi.spyOn(api, 'getPerformance').mockRejectedValue(new Error('server down'))
  wrap(<PerformanceCard />)
  expect(await screen.findByText(/Could not load performance/)).toBeInTheDocument()
  expect(screen.queryByText(/Not enough data/)).not.toBeInTheDocument()
})
