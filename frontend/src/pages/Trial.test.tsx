import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'
import * as api from '../lib/api'
import type { Trial as TrialData } from '../lib/types'
import Trial from './Trial'

const member = { share: 0.25, return: 0, today: 0, holdings: [], last: null, trades: 0, backtest: { older: 1, recent: 1 } }
const base: TrialData = {
  enabled: true, started_on: null, judged_on: null, days: 0, clock: { open: true, next: '2026-12-23T15:30:00-05:00' }, stats: null,
  members: [
    { ...member, id: 'intraday', name: 'Nasdaq intraday', what: 'a', holdings: [{ symbol: 'QQQ', share: -0.9, price: 660 }], return: 0.0123,
      last: { day: '2026-12-23', at: '2026-12-23T15:00:00Z', price: 660, lower: 663, upper: 673 } },
    { ...member, id: 'flows', name: 'Fund rebalancing', what: 'b', last: { day: '2026-12-23', at: '2026-12-23T20:50:00Z', position: -0.4 } },
    { ...member, id: 'calm', name: 'Calm markets', what: 'c', last: { day: '2026-12-23', at: '2026-12-23T20:50:00Z', vix: 15, vix3m: 19 } },
    { ...member, id: 'coins', name: 'Bitcoin and Ethereum trend', what: 'd', last: { day: '2026-12-23', at: '2026-12-23T00:07:00Z', BTC_strength: 2 / 9, ETH_strength: 1 } },
  ],
  backtest: { from: '2007-06', to: '2026-03', a_year: 0.103, recent_a_year: 0.101, older: 1.49, recent: 1.05, max_drawdown: -0.105,
    unseen: { from: '2026-04', days: 168, return: 0.038, sharpe: 0.47, intraday_return: 0.089, intraday_sharpe: 1.21, spy_return: 0.133 } },
  alpaca: { on: false, trades: 0, slippage: null, error: null },
  curve: { dates: [], trial: [], spy: null }, decisions: { done: 0, missed: 0 }, trades: [],
}
const show = (t: Partial<TrialData>) => {
  vi.spyOn(api, 'getTrial').mockResolvedValue({ ...base, ...t })
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><Trial /></MemoryRouter></QueryClientProvider>)
}

test('says plainly that no money is on it and what each strategy sees', async () => {
  show({})
  expect(await screen.findByText(/there is no money on them/)).toBeInTheDocument()
  expect(screen.getByText('QQQ is below its usual range')).toBeInTheDocument()
  expect(screen.getByText('Short QQQ 90%')).toBeInTheDocument()
  expect(screen.getByText(/too many stocks and must sell/)).toBeInTheDocument()
  expect(screen.getByLabelText('BTC: 2 of 9 trends up')).toBeInTheDocument()
  expect(screen.getByText('No trades yet')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Admin, Connections' })).toHaveAttribute('href', '/admin?tab=alpaca')
})

test('compares Alpaca paper fills with the price decided on', async () => {
  show({ alpaca: { on: true, trades: 12, slippage: 0.00008, error: null } })
  expect(await screen.findByText(/12 fills, on average 0.008% worse/)).toBeInTheDocument()
})

test('shows its trades, the missed decisions and the day it is judged', async () => {
  show({ started_on: '2026-12-23', judged_on: '2027-12-23', days: 2, stats: { return: 0.004, max_drawdown: -0.001, sharpe: null },
    decisions: { done: 20, missed: 3 }, curve: { dates: ['2026-12-23', '2026-12-24'], trial: [1.001, 1.004], spy: null },
    trades: [{ id: 1, at: '2026-12-23T20:50:04Z', member: 'Calm markets', symbol: 'SVXY', units: 179, price: 55.8, amount: 9990, reason: 'VIX below its 3-month level: calm' }] })
  expect(await screen.findByText('Dec 23, 2027')).toBeInTheDocument()
  expect(screen.getByText('+0.40%')).toBeInTheDocument()
  expect(screen.getByText(/3 of 23 decisions were missed/)).toBeInTheDocument()
  expect(screen.getByText('Calm markets: VIX below its 3-month level: calm')).toBeInTheDocument()
  expect(screen.getByText('Needs 60 days. In the past: 1.05')).toBeInTheDocument()
})
