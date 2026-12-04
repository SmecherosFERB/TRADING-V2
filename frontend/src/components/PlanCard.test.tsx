import { render, screen } from '@testing-library/react'
import { PlanCard } from './SignalCards'
import type { Signal } from '../lib/types'

const base = {
  id: 1, market: 'stocks', entry: 28, stop: 23.87, target_2r: 36.26, target_3r: 40.39, qty: 24, risk_amount: 99.16,
  position_value: 672, entry_type: 'next_open',
  sizing: { capital: 10000, risk_pct: 1, effective_risk_pct: 1, exposure_ceiling: 29, entries: 'yes' },
  plan_now: { qty: 4, risk_amount: 16.52, position_value: 112, effective_risk_pct: 2, capital: 1000, risk_pct: 2 },
} as unknown as Signal

test('shows the plan re-sized with current settings when it differs', () => {
  render(<PlanCard s={base} />)
  expect(screen.getByText(/With your current settings/)).toHaveTextContent('4')
  expect(screen.getByText(/Sized on signal date/)).toHaveTextContent('10,000')
})

test('hides the current-settings line when identical', () => {
  render(<PlanCard s={{ ...base, plan_now: { ...base.plan_now!, qty: 24 } } as Signal} />)
  expect(screen.queryByText(/With your current settings/)).not.toBeInTheDocument()
})

test('short plan wording and positive risk', () => {
  const short = { ...base, direction: 'short', entry: 50, stop: 53, target_2r: 44, target_3r: 41, entry_type: 'buy_stop' } as unknown as Signal
  render(<PlanCard s={short} />)
  expect(screen.getByText('Sell stop at 50.00')).toBeInTheDocument()
  expect(screen.getByText('only if price falls to this level')).toBeInTheDocument()
  expect(screen.getByText('risk 3.00 / unit')).toBeInTheDocument()
})
