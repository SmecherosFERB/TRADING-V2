import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import type { Position, Regime, Signal } from '../lib/types'
import { PORTFOLIOS } from '../test/portfolios'
import { TodayPlan } from './TodayPlan'

const sig = (id: number, symbol: string, action: string, market = 'stocks') =>
  ({ id, symbol, market, status: 'confirmed', action, action_now: { action, qty: 1, risk_amount: 1, reasons: [] }, reasons: [], outcome: null }) as unknown as Signal
const pos = (symbol: string, text: string) => ({ id: 1, symbol, alerts: [{ id: 2, kind: 'stop_hit', key: 'k', level: 'sell', text, created_at: '', dismissed: false }] }) as unknown as Position
const regime = (entries: string, zone: string) => ({ entries, zone, score: 11 }) as unknown as Regime

test('sells first, then buys, then what is paused and the portfolios — each linked', () => {
  render(<MemoryRouter><TodayPlan positions={[pos('ABSI', 'SELL — stop hit (low 8.70 on Dec 3, stop 8.85)')]}
    signals={[sig(1, 'NVDA', 'buy'), sig(2, 'AMD', 'buy_half'), sig(3, 'ZZZ', 'wait')]}
    regime={{ stocks: regime('yes', 'Risk-on'), crypto: regime('no', 'Risk-off') }}
    portfolios={PORTFOLIOS} /></MemoryRouter>)
  const plan = screen.getByRole('region', { name: 'Your plan for today' })
  const items = within(plan).getAllByRole('listitem').map((li) => li.textContent)
  expect(items).toEqual([
    'Sell: ABSI — stop hit',
    'Buy: NVDA, AMD (half size)',
    'Crypto: no new buys — market Risk-off',
    'Momentum (stocks): 2 holdings, next rebalance Dec 31',
    'Momentum (crypto): in cash (market filter), next rebalance Dec 13',
    'Multi-asset trend: 1 of 3 assets held (SPY), next check Dec 31',
    'Fast crypto trend: BTC, next check Dec 13',
  ])
  expect(within(plan).getByRole('link', { name: 'ABSI' })).toHaveAttribute('href', '/positions')
  expect(within(plan).getByRole('link', { name: 'NVDA' })).toHaveAttribute('href', '/signal/1')
})

test('a quiet day says so', () => {
  render(<MemoryRouter><TodayPlan positions={[]} signals={[sig(3, 'ZZZ', 'wait')]} regime={{ stocks: regime('yes', 'Risk-on'), crypto: null }} /></MemoryRouter>)
  expect(screen.getByText('Nothing to do today: no sells, no buys.')).toBeInTheDocument()
})
