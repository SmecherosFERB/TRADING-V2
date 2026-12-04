import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'
import * as api from '../lib/api'
import { TradeTables, resultOf } from './TradeTables'
import type { PositionsResp, TrackedTrade } from '../lib/types'

const t = (id: number, symbol: string, state: TrackedTrade['state'], r: number | null) => ({
  id, market: 'stocks', symbol, setup: 'pullback', signal_date: '2026-11-0' + id, status: 'watch', action: 'wait', score: 66,
  entry_type: 'buy_stop', entry: 10, stop: 9, target_2r: 12, state, entry_date: r == null ? null : '2026-11-10',
  entry_price: r == null ? null : 10, exit_date: r == null ? null : '2026-11-14', exit_price: r == null ? null : 10 + r, r, bars_held: 3,
}) as TrackedTrade

const positions: PositionsResp = {
  open: [{ id: 5, signal_id: 1, market: 'stocks', symbol: 'ABSI', setup: 'pullback', sector: null, opened_at: '2026-12-02', entry: 10.31,
    qty: 30, initial_stop: 8.85, stop: 8.85, target: 13.23, status: 'open', closed_at: null, exit_price: null, note: '', alerts: [],
    r_now: 0.3, pnl_now: 13.8, days_held: 2, last: 10.77, last_date: '2026-12-03' }],
  closed: [{ id: 6, signal_id: 2, market: 'crypto', symbol: 'SOL', setup: 'vcp', sector: null, opened_at: '2026-11-02', entry: 100,
    qty: 1, initial_stop: 90, stop: 90, target: 120, status: 'closed', closed_at: '2026-11-09', exit_price: 92, note: '', alerts: [],
    r_now: -0.8, pnl_now: -8, days_held: 7, last: 92, last_date: null }],
  summary: { n: 1, win_rate: 0, avg_r: -0.8, total_pnl: -8 }, risk: { open_risk: 43, open_risk_pct: 0.4, max_pct: 6, positions: 1, max_positions: 8 },
}

function setup(market = '') {
  vi.spyOn(api, 'getTrackedTrades').mockResolvedValue([t(4, 'AAA', 'target', 2), t(3, 'BBB', 'stop', -1), t(2, 'CCC', 'pending', null), t(1, 'DDD', 'expired', 0.4)])
  vi.spyOn(api, 'getPositions').mockResolvedValue(positions)
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><TradeTables market={market} setup="" /></MemoryRouter></QueryClientProvider>)
}

test('result labels', () => {
  expect(resultOf('target', 2)).toBe('Win')
  expect(resultOf('stop', -1)).toBe('Loss')
  expect(resultOf('expired', 0.4)).toBe('Win (time exit)')
  expect(resultOf('expired', -0.2)).toBe('Loss (time exit)')
  expect(resultOf('not_triggered', null)).toBe('Not triggered')
  expect(resultOf('pending', null)).toBe('Waiting for entry')
  expect(resultOf('open', null)).toBe('In progress')
})

test('automatic table with filters and my trades table', async () => {
  setup()
  const auto = await screen.findByRole('table', { name: 'All signals picked automatically' })
  expect(within(auto).getAllByRole('row')).toHaveLength(5)  // header + 4
  await userEvent.click(within(screen.getByRole('group', { name: 'Filter automatic signals' })).getByRole('button', { name: /Wins/ }))
  expect(within(screen.getByRole('table', { name: 'All signals picked automatically' })).getAllByRole('row')).toHaveLength(3)
  const mine = await screen.findByRole('table', { name: 'My trades' })
  expect(within(mine).getByText('ABSI')).toBeInTheDocument()
  expect(within(mine).getByText('Open')).toBeInTheDocument()
  expect(within(mine).getByText('Loss')).toBeInTheDocument()
})

test('my trades follow the market filter', async () => {
  setup('stocks')
  const mine = await screen.findByRole('table', { name: 'My trades' })
  expect(within(mine).queryByText('SOL')).not.toBeInTheDocument()
})

test('shorts are marked in both tables', async () => {
  vi.spyOn(api, 'getTrackedTrades').mockResolvedValue([{ ...t(4, 'SHRT', 'target', 2), direction: 'short' } as TrackedTrade])
  vi.spyOn(api, 'getPositions').mockResolvedValue({ ...positions, open: [{ ...positions.open[0], direction: 'short' }], closed: [] })
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><TradeTables market="" setup="" /></MemoryRouter></QueryClientProvider>)
  const auto = await screen.findByRole('table', { name: 'All signals picked automatically' })
  expect(within(auto).getByText('Short')).toBeInTheDocument()
  expect(within(await screen.findByRole('table', { name: 'My trades' })).getByText('Short')).toBeInTheDocument()
})

test('trailing exits are closed trades', () => {
  expect(resultOf('trail', 1.4)).toBe('Win (trailing exit)')
  expect(resultOf('trail', -0.2)).toBe('Loss (trailing exit)')
})

test('the short marker is violet, not the red used for losses', async () => {
  vi.spyOn(api, 'getTrackedTrades').mockResolvedValue([{ ...t(4, 'SHRT', 'target', 2), direction: 'short' } as TrackedTrade])
  vi.spyOn(api, 'getPositions').mockResolvedValue({ ...positions, open: [], closed: [] })
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><TradeTables market="" setup="" /></MemoryRouter></QueryClientProvider>)
  const auto = await screen.findByRole('table', { name: 'All signals picked automatically' })
  expect(within(auto).getByText('Short').className).toMatch(/violet/)
})
