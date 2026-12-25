import { cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'
import * as api from '../lib/api'
import type { PortfolioOrder, PortfolioTrades } from '../lib/types'
import { ToastProvider } from './Toast'
import { TradesCard } from './TradesCard'

const o = (symbol: string, side: 'buy' | 'sell', qty: number, price: number): PortfolioOrder => ({ key: 'core_book', portfolio: 'Core book', symbol, market: 'stocks',
  side, qty, price, amount: qty * price, rebalance: '2026-12-18', live_at: '2026-12-23T18:00:00Z' })

function setup(d: Partial<PortfolioTrades>) {
  vi.spyOn(api, 'getPortfolioTrades').mockResolvedValue({ orders: [], holdings: [], capital: 10000, ...d })
  const place = vi.spyOn(api, 'placePortfolioTrades').mockResolvedValue({ recorded: 1 })
  const undo = vi.spyOn(api, 'undoPortfolioTrades').mockResolvedValue({ removed: 2 })
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><ToastProvider><TradesCard /></ToastProvider></MemoryRouter></QueryClientProvider>)
  return { place, undo }
}

test('lists what to trade with units, live price and amount', async () => {
  setup({ orders: [o('GLD', 'sell', 2, 400), o('SPY', 'buy', 4.5, 700)] })
  const rows = within(await screen.findByRole('table', { name: 'Trades to place' })).getAllByRole('row')
  expect(rows[1]).toHaveTextContent(/Sell GLD.*Core book.*2.*400.*\$800/)
  expect(rows[2]).toHaveTextContent(/Buy SPY.*4\.5.*700.*\$3,150/)
  expect(screen.getByText(/sized on \$10,000 at live prices/)).toBeInTheDocument()
})

test('names the European fund, its code and whose place it takes', async () => {
  setup({ funds: 'european', orders: [{ ...o('VUAA', 'buy', 40, 140), market: 'europe', stands_for: 'SPY', name: 'Vanguard S&P 500 (Acc)', isin: 'IE00BFMXXD54' }] })
  expect(await screen.findByText('IE00BFMXXD54')).toBeInTheDocument()
  expect(screen.getByText('US stocks')).toBeInTheDocument()
  expect(screen.getByText(/London Stock Exchange/)).toBeInTheDocument()
})

test('tells a European reader where to switch, and waits instead of listing wrong prices', async () => {
  setup({ funds: 'us', orders: [o('SPY', 'buy', 4.5, 700)] })
  expect(await screen.findByRole('link', { name: 'switch to European ones' })).toHaveAttribute('href', '/admin?tab=settings')
})

test('shows why the list is not there yet', async () => {
  setup({ waiting: 'VUAA has no price yet; it comes with the next stocks run' })
  expect(await screen.findByText(/not ready\. VUAA has no price yet/)).toBeInTheDocument()
})

test('says so when one portfolio is still waiting while the other has trades', async () => {
  setup({ waiting: 'Core book: prices from before the last weekly check for GLD (2026-12-15)', orders: [o('ETH', 'buy', 1, 3000)] })
  expect(await screen.findByText(/Not complete yet\. Core book: prices from before.*GLD/)).toBeInTheDocument()
})

test('confirms only the ticked trades, at your own price', async () => {
  const { place } = setup({ orders: [o('GLD', 'sell', 2, 400), o('SPY', 'buy', 4.5, 700)] })
  await userEvent.click(await screen.findByRole('button', { name: 'I placed these' }))
  await userEvent.click(screen.getByRole('checkbox', { name: 'Placed GLD for Core book' }))
  const price = screen.getByLabelText('Price of SPY for Core book')
  await userEvent.clear(price)
  await userEvent.click(screen.getByRole('button', { name: 'Save these trades' }))
  expect(await screen.findByText(/needs a quantity and a price above 0/)).toBeInTheDocument()
  await userEvent.type(price, '701,5')
  await userEvent.click(screen.getByRole('button', { name: 'Save these trades' }))
  await waitFor(() => expect(place).toHaveBeenCalled())
  expect(place.mock.calls[0][0].fills).toEqual([{ key: 'core_book', symbol: 'SPY', side: 'buy', qty: 4.5, price: 701.5 }])
})

test('says when there is nothing to trade, and can take back the last confirmation', async () => {
  const { undo } = setup({ holdings: [{ key: 'core_book', portfolio: 'Core book', symbol: 'SPY', market: 'stocks', qty: 4.5, price: 700, value: 3150, profit: 0 }] })
  expect(await screen.findByText(/match their plan: 1 holding, \$3,150/)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Take back the last confirmation' }))
  await waitFor(() => expect(undo).toHaveBeenCalled())
})

test('says what a minimum fee costs in a year and which setting helps', async () => {
  setup({ orders: [o('SPY', 'buy', 4.5, 700)], fees: { per_order: 1, band_pct: 2.5, orders: 236, usd: 236, pct: 2.62, wide: { band_pct: 10, orders: 45, usd: 45, pct: 0.5 } } })
  expect(await screen.findByText(/236 or so orders cost about \$236 a year, 2\.62% of what it holds/)).toHaveTextContent('at 10% it would be 45 orders and 0.5%')
  expect(screen.getByRole('link', { name: 'smallest change to trade' })).toHaveAttribute('href', '/admin?tab=strategies')
})

test('with a fee it says plainly that a 60/40 has been the better choice, and what that costs', async () => {
  setup({ orders: [o('SPY', 'buy', 4.5, 700)], fees: { per_order: 1, band_pct: 10, orders: 72, usd: 72, pct: 0.8, wide: null,
    mix: [{ period: '2007–2017', book: 0.057, mix: 0.073, book_drop: -0.119, mix_drop: -0.3 }] } })
  const use = vi.spyOn(api, 'putAdminSettings').mockResolvedValue([])
  expect(await screen.findByText('With this fee, a plain 60/40 has been the better choice.')).toBeInTheDocument()
  expect(screen.getByRole('table', { name: /next to a plain 60\/40/ })).toHaveTextContent('2007–2017+5.7% (−11.9%)+7.3% (−30.0%)')
  await userEvent.click(screen.getByRole('button', { name: 'Use the simple 60/40' }))
  await waitFor(() => expect(use).toHaveBeenCalledWith({ 'strategies.core_book.rules': 'simple' }))
})

test('the day before a new check it says to wait, and stops saying so while you confirm', async () => {
  setup({ orders: [o('SPY', 'buy', 4.5, 700)], checked_next: { core_book: '2026-12-24' } })
  expect(await screen.findByText('Better wait for the new list.')).toBeInTheDocument()
  expect(screen.getByRole('note')).toHaveTextContent(/The Core book is checked again after the close on Dec 24/)
  await userEvent.click(screen.getByRole('button', { name: 'I placed these' }))
  expect(screen.queryByText('Better wait for the new list.')).toBeNull()
})

test('names the one portfolio whose trades should wait', async () => {
  setup({ orders: [o('SPY', 'buy', 4.5, 700), { ...o('BTC', 'buy', 0.1, 47000), key: 'crypto_trend', portfolio: 'Fast crypto trend', market: 'crypto' }], checked_next: { crypto_trend: '2026-12-27' } })
  expect(await screen.findByText('Better wait with the Fast crypto trend trades.')).toBeInTheDocument()
})

test('says when the exchange opens next, and that a day is short', async () => {
  setup({ orders: [o('SPY', 'buy', 4.5, 700)], hours: { city: 'London', opens_at: '2030-12-24T08:00:00Z', closes_at: '2030-12-24T12:30:00Z', open: false, early: true } })
  expect(await screen.findByText(/London opens Tuesday, Dec 24, .* your time \(a short day\)/)).toBeInTheDocument()
})

test('the price to confirm keeps the cents of a cheap fund', async () => {
  setup({ orders: [o('DTLA', 'buy', 122, 4.4155), o('VUAA', 'buy', 8, 1143.441)] })
  await userEvent.click(await screen.findByRole('button', { name: 'I placed these' }))
  expect(screen.getByLabelText('Price of DTLA for Core book')).toHaveValue('4.4155')
  expect(screen.getByLabelText('Price of VUAA for Core book')).toHaveValue('1143.44')
})

test('a failed load never looks like an empty list', async () => {
  vi.spyOn(api, 'getPortfolioTrades').mockRejectedValue(new Error('Server error'))
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter><ToastProvider><TradesCard /></ToastProvider></MemoryRouter></QueryClientProvider>)
  expect(await screen.findByText(/Could not load your trades: Server error/)).toBeInTheDocument()
})


test('money added since the last trades is said to wait for the next check', async () => {
  setup({ money_waiting: 5000, holdings: [{ key: 'core_book', portfolio: 'Core book', symbol: 'SPY', market: 'stocks', qty: 4.5, price: 700, value: 3150, profit: 0 }] })
  expect(await screen.findByText(/Nothing to trade until the next check\. The \$5,000 you added since your last trades goes to work then\./)).toBeInTheDocument()
})

test('the first list answers whether to put everything in at once; later lists do not repeat it', async () => {
  setup({ orders: [o('SPY', 'buy', 4.5, 700)] })
  expect(await screen.findByText(/Everything at once, or in parts\?/)).toBeInTheDocument()
  cleanup()
  setup({ orders: [o('SPY', 'buy', 1, 700)], holdings: [{ key: 'core_book', portfolio: 'Core book', symbol: 'GLD', market: 'stocks', qty: 2, price: 400, value: 800, profit: 0 }] as never })
  await screen.findByRole('table', { name: 'Trades to place' })
  expect(screen.queryByText(/Everything at once/)).toBeNull()
})
