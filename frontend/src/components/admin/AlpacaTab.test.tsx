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
  expect(screen.getByRole('link', { name: /Advanced settings → Alpaca paper trading/ })).toHaveAttribute('href', '/admin?tab=settings')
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
  vi.spyOn(api, 'getAlpacaStatus').mockResolvedValue({ ...base, error: 'Alpaca refused the keys — check them in Admin → Advanced settings' })
  wrap()
  expect(await screen.findByText(/Alpaca refused the keys/)).toBeInTheDocument()
})
