import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'
import * as api from '../../lib/api'
import { ToastProvider } from '../Toast'
import { AlpacaTab } from './AlpacaTab'

const wrap = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
  <ToastProvider><MemoryRouter><AlpacaTab /></MemoryRouter></ToastProvider></QueryClientProvider>)
const base = { enabled: true, configured: true, auto: false, paper: true, error: null, account: null, positions: [], orders: [], sent: [] }

test('without keys it explains how to set up a free paper account', async () => {
  vi.spyOn(api, 'getAlpacaStatus').mockResolvedValue({ ...base, enabled: false, configured: false })
  wrap()
  expect(await screen.findByText(/Create a free account at alpaca.markets/)).toBeInTheDocument()
  expect(screen.getByText('Paste both in the Alpaca fields below, switch it on, and switch on “Trade the portfolios too”.')).toBeInTheDocument()
})

test('shows the paper account and sends today’s BUYs', async () => {
  vi.spyOn(api, 'getAlpacaStatus').mockResolvedValue({ ...base, account: { equity: 100000, cash: 98000, buying_power: 196000, status: 'ACTIVE' },
    positions: [{ symbol: 'AAA', qty: 10, avg_entry_price: 100, market_value: 1010, unrealized_pl: 10 }],
    sent: [{ signal_id: 7, symbol: 'AAA', status: 'sent', qty: '10' }] })
  const send = vi.spyOn(api, 'sendAlpacaBuys').mockResolvedValue({ results: [{ signal_id: 8, symbol: 'BBB', status: 'sent' }] })
  wrap()
  expect(await screen.findByText('$100,000')).toBeInTheDocument()
  expect(within(screen.getByRole('table', { name: 'Alpaca positions' })).getByText('AAA')).toBeInTheDocument()
  expect(within(screen.getByRole('table', { name: 'Sent to Alpaca' })).getByText('sent')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: /Send today’s BUYs now/ }))
  expect(send).toHaveBeenCalled()
  expect(await screen.findByText('1 order sent to Alpaca')).toBeInTheDocument()
})

test('says when Alpaca refuses the keys', async () => {
  vi.spyOn(api, 'getAlpacaStatus').mockResolvedValue({ ...base, error: 'Alpaca refused the keys — check them in Admin → Connections' })
  wrap()
  expect(await screen.findByText(/Alpaca refused the keys/)).toBeInTheDocument()
})

test('fills and slippage: measured fills, and a suggested cost only after 30', async () => {
  vi.spyOn(api, 'getAlpacaStatus').mockResolvedValue({ ...base, slippage: { n: 12, avg_pct: 0.18, avg_r: 0.04, suggested_cost: null } })
  render(<QueryClientProvider client={new QueryClient()}><ToastProvider><MemoryRouter><AlpacaTab /></MemoryRouter></ToastProvider></QueryClientProvider>)
  expect(await screen.findByText('+0.18%')).toBeInTheDocument()
  expect(screen.getByText('after 30 fills (12 so far)')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Read fills now' })).toBeInTheDocument()
})

test('portfolios on Alpaca: the ledger per portfolio and a send button', async () => {
  vi.spyOn(api, 'getAlpacaStatus').mockResolvedValue({ ...base, trade_portfolios: true,
    portfolios: { holdings: [{ key: 'crypto_trend', symbol: 'BTC', qty: 0.05 }], last_sent: { crypto_trend: '2026-12-20' } } })
  render(<QueryClientProvider client={new QueryClient()}><ToastProvider><MemoryRouter><AlpacaTab /></MemoryRouter></ToastProvider></QueryClientProvider>)
  const table = await screen.findByRole('table', { name: 'Portfolio holdings at Alpaca' })
  expect(within(table).getByText('Fast crypto trend')).toBeInTheDocument()
  expect(within(table).getByText('2026-12-20')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Send rebalances now' })).toBeInTheDocument()
})
