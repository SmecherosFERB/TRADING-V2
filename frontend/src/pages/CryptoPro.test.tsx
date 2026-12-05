import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'
import * as api from '../lib/api'
import CryptoPro from './CryptoPro'

const wrap = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
  <MemoryRouter><CryptoPro /></MemoryRouter></QueryClientProvider>)

test('runs the separate app in its own frame and lists every saved trade from its own database', async () => {
  vi.spyOn(api, 'getProTrades').mockResolvedValue({
    stats: { n: 2, wins: 1, win_rate: 0.5, total_pnl: 3.5, avg_pnl: 1.75, max_drawdown: -2, profit_factor: 2.75 },
    trades: [
      { id: 'p2', symbol: 'ETHUSDT', interval: '5m', direction: -1, leverage: 40, entry_price: 3000, exit_price: 2990, entry_time: 1764900000000, exit_time: 1764903600000, reason: 'TP2', trade_pnl: 5.5, pnl_pct: 55, manual: 0 },
      { id: 'p1', symbol: 'BTCUSDT', interval: '1m', direction: 1, leverage: 40, entry_price: 90000, exit_price: 89900, entry_time: 1764800000000, exit_time: 1764801000000, reason: 'SL', trade_pnl: -2, pnl_pct: -20, manual: 1 },
    ],
  } as never)
  wrap()
  await userEvent.click(screen.getByRole('tab', { name: 'Saved trades' }))
  const table = await screen.findByRole('table', { name: 'Crypto Pro trades' })
  expect(within(table).getAllByRole('row')).toHaveLength(3)
  expect(within(table).getByText('ETHUSDT')).toBeInTheDocument()
  expect(within(table).getByText('Short')).toBeInTheDocument()
  expect(screen.getByText(/2 trades · 50% wins · P&L \+3\.50/)).toBeInTheDocument()
})
