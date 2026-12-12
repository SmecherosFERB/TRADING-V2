import { render, screen, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { vi } from 'vitest'
import * as api from '../lib/api'
import type { AccountTest, PeriodStats } from '../lib/types'
import { AccountTestCard } from './AccountTestCard'

const st = (cagr: number, sharpe: number, dd: number): PeriodStats => ({ cagr, vol: 0.15, sharpe, sortino: sharpe * 1.3, max_drawdown: dd, worst_year: -0.1, best_year: 0.3, days: 2000 })
const row = (a: PeriodStats, r: PeriodStats) => ({ older: a, recent: r, all: a })

test('says plainly whether the whole app beats SPY, with the numbers next to each other', async () => {
  const d: AccountTest = { generated: '2026-12-12', point_in_time: true, start: '2017-12-29', end: '2026-12-03', recent_from: '2023-12-12',
    beats_spy: false, deflated_sharpe: 0.68, psr: 1, trials: 60, skipped_cash: 21561, taken: 690, monthly: {},
    rows: { 'Whole account (as configured)': row(st(0.144, 0.95, -0.234), st(0.153, 0.94, -0.185)),
      'SPY buy & hold': row(st(0.138, 0.77, -0.337), st(0.184, 1.14, -0.188)) },
    curve: [{ d: '2018-01-01', v: 1 }, { d: '2026-12-01', v: 3.3 }], spy_curve: [{ d: '2018-01-01', v: 1 }, { d: '2026-12-01', v: 3.2 }] }
  vi.spyOn(api, 'getAccountTest').mockResolvedValue(d)
  render(<QueryClientProvider client={new QueryClient()}><AccountTestCard /></QueryClientProvider>)
  expect(await screen.findByText('Does not beat SPY by our rule')).toBeInTheDocument()
  const rows = within(screen.getByRole('table', { name: 'Whole-account test' })).getAllByRole('row')
  expect(rows[1]).toHaveTextContent(/Your whole account, as configured\s*\+14\.4%\s*0\.95\s*0\.94\s*−23\.4%/)
  expect(rows[2]).toHaveTextContent(/SPY, buy and hold\s*\+13\.8%\s*0\.77\s*1\.14\s*−33\.7%/)
  expect(screen.getByText(/Deflated Sharpe 0\.68/)).toBeInTheDocument()
  expect(screen.getByText(/21,561 skipped for lack of free cash/)).toBeInTheDocument()
})
