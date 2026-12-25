import { fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MotionConfig } from 'motion/react'
import { MemoryRouter } from 'react-router'
import { afterEach, vi } from 'vitest'
import * as api from '../lib/api'
import type { AccountEquity } from '../lib/types'
import { AccountHero, worstDrop } from './AccountHero'

const base: AccountEquity = {
  capital: 10000, value: 10000, change_day: 0, change_day_pct: 0, open_pnl: 0, realized_pnl: 0, total_pnl: 0, total_pct: 0,
  since: null, points: [], positions_open: 0, open_risk_pct: 0,
}

function show(data: AccountEquity) {
  vi.spyOn(api, 'getAccountEquity').mockResolvedValue(data)
  // reduced motion: numbers show their final value at once
  return render(<MotionConfig reducedMotion="always"><QueryClientProvider client={new QueryClient()}><MemoryRouter><AccountHero /></MemoryRouter></QueryClientProvider></MotionConfig>)
}

afterEach(() => vi.restoreAllMocks())

test('without positions: the starting capital and where the curve comes from', async () => {
  show(base)
  const hero = await screen.findByRole('region', { name: 'Account value' })
  expect(await within(hero).findByText('$10,000')).toBeInTheDocument()
  expect(within(hero).getByText(/curve starts when you confirm your first trades/)).toBeInTheDocument()
  expect(within(hero).queryByRole('img')).not.toBeInTheDocument()
  expect(within(hero).getByText('no positions yet')).toBeInTheDocument()
})

test('with history: value, last day change, curve, ranges and the stat cells', async () => {
  const points = Array.from({ length: 200 }, (_, i) => ({ d: new Date(Date.UTC(2026, 4, 1) + i * 86_400_000).toISOString().slice(0, 10), v: 10000 + i * 5 }))
  show({ ...base, value: 10995, change_day: 5, change_day_pct: 0.0455, open_pnl: 700, realized_pnl: 295, total_pnl: 995,
    total_pct: 9.95, since: '2026-05-01', points, positions_open: 2, open_risk_pct: 1.84 })
  const hero = await screen.findByRole('region', { name: 'Account value' })
  expect(await within(hero).findByText('$10,995')).toBeInTheDocument()
  expect(within(hero).getByText('+$5')).toBeInTheDocument()
  expect(within(hero).getByText('+$700').closest('.text-emerald-400')).not.toBeNull()
  expect(within(hero).getByText('2 positions open')).toBeInTheDocument()
  expect(within(hero).getByText('+9.95%')).toBeInTheDocument()
  expect(within(hero).getByText(/1\.8%/)).toBeInTheDocument()
  const curve = within(hero).getByRole('img')
  expect(curve).toHaveAccessibleName(/^Account value from \$10,535 on Aug 16, 2026 to \$10,995 on /)  // 3M by default
  await userEvent.click(within(hero).getByRole('button', { name: 'All' }))
  expect(within(hero).getByRole('img')).toHaveAccessibleName(/^Account value from \$10,000 on /)
  expect(within(hero).getByText('+$995')).toBeInTheDocument()                 // change over the whole range
  const box = within(hero).getByRole('img').parentElement!
  box.getBoundingClientRect = () => ({ left: 0, width: 100, top: 0, height: 100, right: 100, bottom: 100, x: 0, y: 0, toJSON: () => ({}) })
  fireEvent.pointerMove(box, { clientX: 100 })
  expect(within(box).getAllByText('$10,995').length).toBeGreaterThan(0)       // the readout follows the pointer
})

test('“What moved it” shows where the value comes from and each position’s part', async () => {
  const points = [{ d: '2026-11-02', v: 10000 }, { d: '2026-11-03', v: 10150 }]
  show({ ...base, value: 10150, change_day: 150, change_day_pct: 1.5, open_pnl: 50, realized_pnl: 100, total_pnl: 150, total_pct: 1.5,
    since: '2026-11-02', points, positions_open: 1,
    contributions: [{ id: 1, symbol: 'AAA', market: 'stocks', status: 'open', day_change: 50, total: 50 },
      { id: 2, symbol: 'BBB', market: 'stocks', status: 'closed', day_change: 100, total: 100 }] })
  const hero = await screen.findByRole('region', { name: 'Account value' })
  const toggle = await within(hero).findByRole('button', { name: /What moved it/ })
  expect(toggle).toHaveAttribute('aria-expanded', 'false')
  await userEvent.click(toggle)
  expect(within(hero).getByLabelText('How the value is made')).toHaveTextContent(
    '$10,150=starting capital $10,000+profit from what you sold +$100+open profit at the last close +$50')
  const rows = within(within(hero).getByRole('table')).getAllByRole('row')
  expect(within(rows[1]).getByRole('link', { name: 'AAA' })).toHaveAttribute('href', '#position-1')   // jumps to its row below
  expect(rows[1]).toHaveTextContent(/AAA\s*Holding\s*\+\$50\s*\+\$50/)
  expect(rows[2]).toHaveTextContent(/BBB\s*Sold\s*\+\$100\s*\+\$100/)
})

test('next to SPY: the same money, and what the difference is', async () => {
  const points = [{ d: '2026-11-02', v: 10000 }, { d: '2026-11-03', v: 10100 }]
  show({ ...base, value: 10100, since: '2026-11-02', points, total_pct: 1, positions_open: 1, spy: { points: [10000, 10250], value: 10250, return_pct: 2.5 } })
  const hero = await screen.findByRole('region', { name: 'Account value' })
  const line = await within(hero).findByText(/The same money in SPY/)
  expect(line).toHaveTextContent('The same money in SPY would be $10,250 (+2.50%): you have $150 less. Less than a year says little')
})

test('next to the plan: whether the rules or the trades left out made the difference', async () => {
  const points = [{ d: '2026-11-02', v: 10000 }, { d: '2026-11-03', v: 10100 }]
  const shown = { ...base, value: 10100, since: '2026-11-02', points, total_pct: 1, positions_open: 1, plan: { value: 10300, return_pct: 3 } }
  const page = show(shown)
  const line = await screen.findByText(/Following the plan to the letter/)
  expect(line).toHaveTextContent('$10,300 (+3.00%). You have $200 less, from trades left out')
  page.unmount()
  show({ ...shown, plan: { value: 10110, return_pct: 1.1 } })
  expect(await screen.findByText(/Following the plan to the letter/)).toHaveTextContent('You are as good as level with it.')
})

test('money added is not a gain, and can be entered and removed', async () => {
  const points = [{ d: '2026-11-02', v: 10000 }, { d: '2026-11-03', v: 11100 }]
  const add = vi.spyOn(api, 'addMoney').mockResolvedValue({ capital: 11500 })
  const remove = vi.spyOn(api, 'removeMoney').mockResolvedValue({ capital: 10000 })
  show({ ...base, capital: 11000, start: 10000, added: 1000, money: [{ id: 7, on: '2026-11-03', amount: 1000 }], value: 11100, total_pnl: 100,
    since: '2026-11-02', points, total_pct: 1, positions_open: 1 })
  const hero = await screen.findByRole('region', { name: 'Account value' })
  expect(await within(hero).findByText(/^Nov 02, 2026 to/)).toHaveTextContent('+$100')
  await userEvent.click(within(hero).getByRole('button', { name: /Money added or taken out/ }))
  const save = within(hero).getByRole('button', { name: 'Save' })
  expect(save).toBeDisabled()
  await userEvent.click(within(hero).getByRole('button', { name: 'Taken out' }))
  await userEvent.type(within(hero).getByLabelText('Amount in $'), '1,500')
  fireEvent.change(within(hero).getByLabelText('On'), { target: { value: '2026-11-04' } })
  await userEvent.click(save)
  expect(add).toHaveBeenCalledWith('2026-11-04', -1500)
  await userEvent.click(within(hero).getByRole('button', { name: 'Remove $1,000 of Nov 03, 2026 (entered by mistake)' }))
  expect(remove).toHaveBeenCalledWith(7)
})

test('money added is named on the curve, and neither it nor a withdrawal counts in the worst drop', async () => {
  const points = [{ d: '2026-11-02', v: 10000 }, { d: '2026-11-03', v: 9000 }, { d: '2026-11-04', v: 14000 }, { d: '2026-11-05', v: 9000 }]
  const paid = [{ id: 1, on: '2026-11-04', amount: 5000 }, { id: 2, on: '2026-11-05', amount: -5000 }]
  expect(worstDrop(points, paid)).toBeCloseTo(-10)
  expect(worstDrop([], [])).toBe(0)
  show({ ...base, points, money: paid, since: '2026-11-02' })
  expect(await screen.findByText('$5,000 added')).toBeInTheDocument()
  expect(screen.getByText('$5,000 taken out')).toBeInTheDocument()
  expect(screen.getByText('Worst drop').parentElement).toHaveTextContent('−10.0')
  expect(screen.queryByText('Open risk')).toBeNull()
})
