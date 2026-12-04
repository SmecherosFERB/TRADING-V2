import { render, screen } from '@testing-library/react'
import { ActionBadge, orderLine, actionOf } from './ActionBadge'
import type { Signal } from '../lib/types'

test('labels', () => {
  render(<><ActionBadge action="buy" /><ActionBadge action="buy_half" /><ActionBadge action="wait" /><ActionBadge action="skip" /><ActionBadge action="expired" /></>)
  for (const t of ['BUY', 'BUY ½', 'WAIT', 'SKIP', 'EXPIRED']) expect(screen.getByText(t)).toBeInTheDocument()
})

test('order line and fallback action', () => {
  const s = { entry_type: 'buy_stop', entry: 10.31, stop: 8.85, target_2r: 13.23, qty: 34, market: 'stocks', status: 'watch',
    action_now: { action: 'buy_half', qty: 17, risk_amount: 24.8, reasons: [] } } as unknown as Signal
  expect(orderLine(s)).toBe('Buy stop 10.31 · stop 8.85 · target 13.23 · 17 shares')
  expect(orderLine({ ...s, entry_type: 'next_open' } as Signal)).toBe('Buy at next open · stop 8.85 · target 13.23 · 17 shares')
  expect(actionOf({ status: 'confirmed' } as Signal)).toBe('buy')
  expect(actionOf(s)).toBe('buy_half')
})

test('short labels and order line', () => {
  render(<><ActionBadge action="short" /><ActionBadge action="short_half" /></>)
  expect(screen.getByText('SHORT')).toBeInTheDocument()
  expect(screen.getByText('SHORT ½')).toBeInTheDocument()
  const s = { entry_type: 'next_open', entry: 50, stop: 53, target_2r: 44, qty: 10, market: 'stocks', status: 'confirmed', direction: 'short',
    action_now: { action: 'short', qty: 8, risk_amount: 24, reasons: [] } } as unknown as Signal
  expect(orderLine(s)).toBe('Sell short at next open · stop 53.00 · target 44.00 · 8 shares')
  expect(orderLine({ ...s, entry_type: 'buy_stop' } as Signal)).toBe('Sell short stop 50.00 · stop 53.00 · target 44.00 · 8 shares')
})
