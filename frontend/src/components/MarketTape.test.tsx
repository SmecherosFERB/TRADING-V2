import { render, screen, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'
import * as api from '../lib/api'
import type { Signal } from '../lib/types'
import { MarketTape } from './MarketTape'

const sig = (id: number, symbol: string, action: string, score: number, market = 'stocks') => ({
  id, symbol, market, setup: 'pullback', status: 'confirmed', score, action, reasons: [], entry: 10, stop: 9,
  action_now: { action, qty: 10, risk_amount: 10, reasons: [] }, outcome: null, context: null,
}) as unknown as Signal

test('runs today\'s actions, sells and the market state, each clickable, with the loop copy hidden from screen readers', async () => {
  vi.spyOn(api, 'getSignals').mockResolvedValue([sig(1, 'NVDA', 'buy', 78), sig(2, 'ZZZ', 'wait', 55), sig(3, 'SOL', 'short', 70, 'crypto')])
  vi.spyOn(api, 'getPositions').mockResolvedValue({ open: [{ id: 4, signal_id: 9, symbol: 'ABSI', market: 'stocks', alerts: [
    { id: 1, kind: 'stop_hit', key: 'k', level: 'sell', text: 'SELL — stop hit', created_at: '', dismissed: false }] }],
    closed: [], summary: { n: 0, win_rate: null, avg_r: null, total_pnl: 0 }, risk: { open_risk: 0, open_risk_pct: 0, max_pct: 6, positions: 1, max_positions: 8 } } as never)
  vi.spyOn(api, 'getRegime').mockResolvedValue({ stocks: { market: 'stocks', score: 72, zone: 'Risk-on', entries: 'yes' },
    crypto: { market: 'crypto', score: 11, zone: 'Risk-off', entries: 'no' } } as never)
  vi.spyOn(api, 'getTape').mockResolvedValue([{ symbol: 'VUAA', market: 'stocks', look: 'SPY', price: 143.44, change: -0.0123 }])
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><MarketTape /></MemoryRouter></QueryClientProvider>)
  const tape = await screen.findByRole('region', { name: 'Market tape' })
  expect(await within(tape).findByRole('link', { name: /NVDA Buy 78/ })).toHaveAttribute('href', '/signal/1')
  expect(within(tape).getByRole('link', { name: /SOL Short 70/ })).toBeInTheDocument()
  expect(within(tape).getByRole('link', { name: /ABSI SELL — stop hit/ })).toHaveAttribute('href', '/positions')
  expect(within(tape).getByRole('link', { name: /Crypto Risk-off 11/ })).toBeInTheDocument()
  expect(await within(tape).findByRole('link', { name: 'VUAA 143.44 −1.23%' })).toHaveAttribute('href', '/look?symbol=SPY&market=stocks')
  expect(within(tape).queryByText('ZZZ')).not.toBeInTheDocument()           // waits are not news
  expect(within(tape).getAllByRole('link', { name: /NVDA/ })).toHaveLength(1)  // the loop copy is aria-hidden
})
