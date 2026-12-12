import { render, screen, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import type { Signal } from '../lib/types'
import { ToastProvider } from './Toast'
import { PlanBlock } from './PlanBlock'

const base = {
  id: 1, market: 'stocks', symbol: 'ABC', status: 'confirmed', action: 'buy', entry: 28, stop: 23.87, target_2r: 36.26, target_3r: 40.39,
  qty: 24, risk_amount: 99.16, position_value: 672, entry_type: 'next_open', reasons: [], exit_mode: 'partial_trail',
  sizing: { capital: 10000, risk_pct: 1, effective_risk_pct: 1, exposure_ceiling: 29, entries: 'yes' },
  plan_now: { qty: 4, risk_amount: 16.52, position_value: 112, effective_risk_pct: 2, capital: 1000, risk_pct: 2 },
} as unknown as Signal

const show = (s: Signal) => render(
  <QueryClientProvider client={new QueryClient()}><ToastProvider><MemoryRouter><PlanBlock s={s} /></MemoryRouter></ToastProvider></QueryClientProvider>)

test('one block: what to do, the price ladder from the top price down, and today’s size', () => {
  show({ ...base, entry_type: 'buy_stop',
    action_now: { action: 'buy_half', qty: 2, risk_amount: 8.26, reasons: ['Half size: earnings on Thu Dec 17 (in 8 trading days), likely while you still hold it'] } } as Signal)
  const plan = screen.getByRole('region', { name: 'Trade plan' })
  expect(within(plan).getByText('BUY ½')).toBeInTheDocument()
  expect(plan).toHaveTextContent('Buy 2 shares with a buy stop at 28.00.')
  expect(within(plan).getByText(/Half size: earnings on Thu Dec 17/)).toBeInTheDocument()
  const rungs = within(within(plan).getByRole('list', { name: 'Price levels' })).getAllByRole('listitem')
  expect(rungs.map((r) => r.querySelector('span.w-24')?.textContent)).toEqual(['Target 3R', 'Target 2R', 'Entry', 'Stop'])
  expect(rungs[1]).toHaveTextContent('+29.5%')
  expect(rungs[3]).toHaveTextContent('−14.7%, risk 4.13 / unit')
  expect(within(plan).getByText('Quantity').nextSibling).toHaveTextContent('2')
  expect(within(plan).getByText('Position value').nextSibling).toHaveTextContent('56')
  expect(within(plan).getByRole('button', { name: 'I bought this' })).toBeInTheDocument()
})

test('notes the size from the signal day and the size with today’s settings when they differ', () => {
  show(base)
  expect(screen.getByText(/With your current settings/)).toHaveTextContent('4')
  expect(screen.getByText(/Sized on signal date/)).toHaveTextContent('10,000')
  expect(screen.getByText('At the open')).toBeInTheDocument()
})

test('a skipped signal says why instead of an order; shorts put the stop on top', () => {
  show({ ...base, action_now: { action: 'skip', qty: 0, risk_amount: 0, reasons: ['Earnings on Thu Dec 10 (in 3 trading days): a report gap can jump over the stop'] } } as Signal)
  expect(screen.getByRole('region', { name: 'Trade plan' })).toHaveTextContent(/^SKIPTrade plan.*Earnings on Thu Dec 10/)
  const short = { ...base, direction: 'short', entry: 50, stop: 53, target_2r: 44, target_3r: 41, entry_type: 'buy_stop' } as unknown as Signal
  show(short)
  expect(screen.getByText('Sell stop at 50.00')).toBeInTheDocument()
  const rungs = within(screen.getAllByRole('list', { name: 'Price levels' })[1]).getAllByRole('listitem')
  expect(rungs[0]).toHaveTextContent(/^Stop53\.00\+6\.0%, risk 3\.00 \/ unit$/)
  expect(rungs[1]).toHaveTextContent('fills if price falls to it')
})

test('shows the round-trip costs of this position and flags them when they eat more than 0.5%', () => {
  show({ ...base, costs_now: { fees_usd: 4, fx_usd: 0.56, trading_usd: 0.11, total_usd: 4.67, total_pct: 4.17 } } as Signal)
  expect(screen.getByText(/Round-trip costs ≈ \$4\.67 \(4\.17% of the position: fees \$4\.00, currency \$0\.56\) — high for this size\./)).toBeInTheDocument()
})
