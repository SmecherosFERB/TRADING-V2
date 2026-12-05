import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import type { CoreTrend, Position, Regime, Signal } from '../lib/types'
import { TodayPlan } from './TodayPlan'

const sig = (id: number, symbol: string, action: string, market = 'stocks') =>
  ({ id, symbol, market, status: 'confirmed', action, action_now: { action, qty: 1, risk_amount: 1, reasons: [] }, reasons: [], outcome: null }) as unknown as Signal
const pos = (symbol: string, text: string) => ({ id: 1, symbol, alerts: [{ id: 2, kind: 'stop_hit', key: 'k', level: 'sell', text, created_at: '', dismissed: false }] }) as unknown as Position
const regime = (entries: string, zone: string) => ({ entries, zone, score: 11 }) as unknown as Regime

test('sells first, then buys, then what is paused and the core trend — each linked', () => {
  render(<MemoryRouter><TodayPlan positions={[pos('ABSI', 'SELL — stop hit (low 8.70 on Dec 3, stop 8.85)')]}
    signals={[sig(1, 'NVDA', 'buy'), sig(2, 'AMD', 'buy_half'), sig(3, 'ZZZ', 'wait')]}
    regime={{ stocks: regime('yes', 'Risk-on'), crypto: regime('no', 'Risk-off') }}
    core={{ available: true, coins: [{ symbol: 'BTC', weight: 0 }, { symbol: 'ETH', weight: 0.2 }] } as unknown as CoreTrend} /></MemoryRouter>)
  const plan = screen.getByRole('region', { name: 'Your plan for today' })
  const items = within(plan).getAllByRole('listitem').map((li) => li.textContent)
  expect(items).toEqual([
    'Sell: ABSI — stop hit',
    'Buy: NVDA, AMD (half size)',
    'Crypto: no new buys — market Risk-off',
    'Core trend: ETH 20% of the core budget, BTC in cash',
  ])
  expect(within(plan).getByRole('link', { name: 'ABSI' })).toHaveAttribute('href', '/positions')
  expect(within(plan).getByRole('link', { name: 'NVDA' })).toHaveAttribute('href', '/signal/1')
})

test('a quiet day says so', () => {
  render(<MemoryRouter><TodayPlan positions={[]} signals={[sig(3, 'ZZZ', 'wait')]} regime={{ stocks: regime('yes', 'Risk-on'), crypto: null }} core={undefined} /></MemoryRouter>)
  expect(screen.getByText('Nothing to do today: no sells, no buys.')).toBeInTheDocument()
})
