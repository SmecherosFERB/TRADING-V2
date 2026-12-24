import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { vi } from 'vitest'
import * as api from '../lib/api'
import type { YourTrades } from '../lib/types'
import { TradesByYear } from './TradesByYear'

function show(data: YourTrades) {
  vi.spyOn(api, 'getYourTrades').mockResolvedValue(data)
  return render(<QueryClientProvider client={new QueryClient()}><TradesByYear /></QueryClientProvider>)
}

test('profit by year, the latest trades and the file with all of them', async () => {
  const trade = { on: '2026-12-21', symbol: 'SPY', market: 'stocks' as const, source: 'Core book', side: 'buy', units: 5, price: 600, amount: 3000, profit: null }
  show({ years: [{ year: 2026, trades: 10, stocks: 120.5, crypto: -30 }], trades: [{ ...trade, side: 'sell', profit: 120.5 }, ...Array.from({ length: 9 }, () => trade)] })
  await userEvent.click(await screen.findByRole('button', { name: /Trades and profit by year/ }))
  expect(within(screen.getByRole('table', { name: 'Profit by year' })).getAllByRole('row')[1]).toHaveTextContent('202610+$120.50−$30.00')
  expect(within(screen.getByRole('table', { name: 'Latest trades' })).getAllByRole('row')).toHaveLength(8)
  expect(screen.getByRole('link', { name: /Download all trades/ })).toHaveAttribute('href', '/api/account/trades.csv')
})

test('stays away while there is no trade', async () => {
  const { container } = show({ years: [], trades: [] })
  await vi.waitFor(() => expect(api.getYourTrades).toHaveBeenCalled())
  expect(container).toBeEmptyDOMElement()
})
