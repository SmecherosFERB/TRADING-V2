import { cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'
import * as api from '../lib/api'
import Positions from './Positions'
import { ToastProvider } from '../components/Toast'
import type { PositionsResp } from '../lib/types'

const data: PositionsResp = {
  open: [{ id: 3, signal_id: 7, market: 'stocks', symbol: 'ABSI', setup: 'pullback', sector: 'Health Technology', opened_at: '2026-12-02',
    entry: 10.4, qty: 30, initial_stop: 8.85, stop: 8.85, target: 13.23, status: 'open', closed_at: null, exit_price: null, note: '',
    alerts: [{ id: 11, kind: 'offering', key: 'k', level: 'sell', text: 'SELL — share offering filed Dec 4 (424B5)', created_at: '', dismissed: false }],
    r_now: 0.4, pnl_now: 18.6, days_held: 1, last: 11.02, last_date: '2026-12-03' }],
  closed: [], summary: { n: 0, win_rate: null, avg_r: null, total_pnl: 0 },
  risk: { open_risk: 420, open_risk_pct: 4.2, max_pct: 6, positions: 1, max_positions: 8 },
}

function setup(d = data, account = {}) {
  vi.spyOn(api, 'getPositions').mockResolvedValue(d)
  vi.spyOn(api, 'getAccountEquity').mockResolvedValue({ capital: 10000, value: 10000, change_day: 0, change_day_pct: 0, open_pnl: 0,
    realized_pnl: 0, total_pnl: 0, total_pct: 0, since: null, points: [], positions_open: 0, open_risk_pct: 0, ...account })
  render(<QueryClientProvider client={new QueryClient()}><ToastProvider><MemoryRouter><Positions /></MemoryRouter></ToastProvider></QueryClientProvider>)
}

test('risk meter, alert dismiss and close', async () => {
  setup()
  expect(await screen.findByText(/4\.2% of 6%/)).toBeInTheDocument()
  expect(screen.getByText('SELL — share offering filed Dec 4 (424B5)')).toBeInTheDocument()
  const dismiss = vi.spyOn(api, 'dismissAlert').mockResolvedValue({ dismissed: 11 })
  await userEvent.click(screen.getByRole('button', { name: /Keep ABSI position/ }))
  await waitFor(() => expect(dismiss).toHaveBeenCalledWith(3, 11))
  const close = vi.spyOn(api, 'closePosition').mockResolvedValue({} as never)
  await userEvent.click(screen.getByRole('button', { name: /close ABSI/ }))
  await userEvent.type(screen.getByLabelText('Exit price'), '11.5')
  await userEvent.click(screen.getByRole('button', { name: 'Confirm close' }))
  await waitFor(() => expect(close).toHaveBeenCalledWith(3, 11.5, expect.stringMatching(/^\d{4}-\d{2}-\d{2}$/)))
})

test('delete a mistaken position after confirming', async () => {
  setup()
  const del = vi.spyOn(api, 'deletePosition').mockResolvedValue({ deleted: 3 })
  vi.spyOn(window, 'confirm').mockReturnValue(true)
  await userEvent.click(await screen.findByRole('button', { name: /Delete ABSI \(recorded by mistake\)/ }))
  await waitFor(() => expect(del).toHaveBeenCalledWith(3))
})

test('shows an error instead of loading forever, names each dismiss button, and the risk bar is a meter', async () => {
  vi.spyOn(api, 'getPositions').mockRejectedValueOnce(new Error('boom'))
  const { unmount } = render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><ToastProvider><MemoryRouter><Positions /></MemoryRouter></ToastProvider></QueryClientProvider>)
  expect(await screen.findByText(/Could not load your positions/)).toBeInTheDocument()
  unmount()
  setup()
  expect(await screen.findByRole('button', { name: /Keep ABSI position — dismiss/ })).toBeInTheDocument()
  const meter = screen.getByRole('meter', { name: 'Open risk' })
  expect(meter).toHaveAttribute('aria-valuenow', '4.2')
})

test('a failed dismiss and an invalid stop show an error', async () => {
  setup()
  vi.spyOn(api, 'dismissAlert').mockRejectedValue(new Error('nope'))
  await userEvent.click(await screen.findByRole('button', { name: /Keep ABSI position/ }))
  expect(await screen.findByText(/Could not dismiss: nope/)).toBeInTheDocument()
  const stop = screen.getByLabelText('Stop for ABSI')
  await userEvent.clear(stop)
  await userEvent.type(stop, 'abc')
  await userEvent.click(screen.getByRole('button', { name: /Save/ }))
  expect(await screen.findByText(/Enter a stop price above 0/)).toBeInTheDocument()
})

test('a failed background refresh keeps showing the positions already loaded', async () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  qc.setQueryData(['positions'], data)
  vi.spyOn(api, 'getPositions').mockRejectedValue(new Error('blip'))
  render(<QueryClientProvider client={qc}><ToastProvider><MemoryRouter><Positions /></MemoryRouter></ToastProvider></QueryClientProvider>)
  await waitFor(() => expect(api.getPositions).toHaveBeenCalled())
  await new Promise((r) => setTimeout(r, 20))
  expect(screen.getByText(/4\.2% of 6%/)).toBeInTheDocument()
  expect(screen.queryByText(/Could not load your positions/)).not.toBeInTheDocument()
})

test('the account value sits on top of My positions', async () => {
  setup()
  expect(await screen.findByRole('region', { name: 'Account value' })).toBeInTheDocument()
})

test('free cash for new BUYs is shown next to open risk', async () => {
  vi.spyOn(api, 'getPositions').mockResolvedValue({ ...data, cash: { free: 1500, portfolio_pct: 75, check: true } })
  vi.spyOn(api, 'getAccountEquity').mockResolvedValue({ capital: 10000, value: 10000, change_day: 0, change_day_pct: 0, open_pnl: 0,
    realized_pnl: 0, total_pnl: 0, total_pct: 0, since: null, points: [], positions_open: 0, open_risk_pct: 0 })
  render(<QueryClientProvider client={new QueryClient()}><ToastProvider><MemoryRouter><Positions /></MemoryRouter></ToastProvider></QueryClientProvider>)
  expect(await screen.findByText('Free cash for new BUYs')).toBeInTheDocument()
  expect(screen.getByText('$1,500')).toBeInTheDocument()
  expect(screen.getByText('after the portfolios (75% of capital) and open positions')).toBeInTheDocument()
})

test('lists what the portfolios hold, with each profit', async () => {
  vi.spyOn(api, 'getPortfolioTrades').mockResolvedValue({ orders: [], capital: 10000, holdings: [
    { key: 'core_book', portfolio: 'Core book', symbol: 'SPY', market: 'stocks', qty: 5, price: 700, value: 3500, profit: 120.4 },
    { key: 'crypto_trend', portfolio: 'Fast crypto trend', symbol: 'BTC', market: 'crypto', qty: 0.01, price: 47000, value: 470, profit: -30 }] })
  setup()
  const rows = within(await screen.findByRole('table', { name: 'Portfolio holdings' })).getAllByRole('row').slice(1).map((r) => r.textContent)
  expect(rows[0]).toMatch(/SPYUS stocks, Core book5.*\$3,50035\.0%35\.0%\+\$120$/)
  expect(rows[1]).toMatch(/BTCBitcoin, Fast crypto trend0\.01.*\$470.*−\$30$/)
  expect(rows).toHaveLength(2)                    // the account also holds a signal: what is left in cash isn't known here
})

test('with all the money in the portfolios and no signal bought, the empty signal cards stay away', async () => {
  setup({ ...data, open: [], cash: { free: 0, portfolio_pct: 100, check: true } })
  expect(await screen.findByText(/Bought one of the daily signals as well/)).toBeInTheDocument()
  expect(screen.queryByText(/Open signals/)).toBeNull()
  expect(screen.queryByRole('meter')).toBeNull()
})

test('the holdings show what is left in cash, and ask about money that was never entered', async () => {
  const hold = (qty: number) => ({ orders: [], capital: 10000, holdings: [
    { key: 'core_book', portfolio: 'Core book', symbol: 'CSPX', market: 'europe' as const, qty, price: 700, value: qty * 700, profit: 0, stands_for: 'SPY' }] })
  vi.spyOn(api, 'getPortfolioTrades').mockResolvedValue(hold(10))
  setup(data, { positions_open: 1 })
  const table = await screen.findByRole('table', { name: 'Portfolio holdings' })
  expect(within(table).getByRole('cell', { name: /CSPX\s*US stocks/ })).toBeInTheDocument()
  expect((await within(table).findByText('not invested')).closest('tr')).toHaveTextContent('$3,00030.0%')
  cleanup()
  vi.spyOn(api, 'getPortfolioTrades').mockResolvedValue(hold(16))
  setup(data, { positions_open: 1 })
  expect(await screen.findByText(/worth \$1,200 more than the account\. Did you add money\?/)).toBeInTheDocument()
  expect(screen.queryByText('not invested')).toBeNull()
})
