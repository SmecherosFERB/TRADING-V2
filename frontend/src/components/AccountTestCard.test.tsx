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
    curve: [{ d: '2018-01-01', v: 1 }, { d: '2026-12-01', v: 3.3 }], spy_curve: [{ d: '2018-01-01', v: 1 }, { d: '2026-12-01', v: 3.2 }],
    signals: { profit_factor: 1.37, monte_carlo: { runs: 2000, median: -0.102, worst_5pct: -0.159, history: -0.13 } },
    robustness: { robust: false, beat: 5, runs: 8, worst_sharpe: 0.81, worst_dd: -0.29, variants: [] },
    edge: { rolling: { windows: 73, sharpe_share: 0.62, return_share: 0.4, years: 3 }, bootstrap: { runs: 2000, p5: -0.12, median: 0.3, p95: 0.8, share_above_zero: 0.8 } },
    cost_stress: [{ multiple: 2, beats_spy: false, sharpe_all: 1.34, sharpe_recent: 0.98, cagr: 0.198 }],
    orders: { n: 40, older: { low: 1.26, median: 1.54, high: 1.74 }, recent: { low: 0.74, median: 1.26, high: 1.7 }, beat_spy_older: 1, beat_spy_recent: 0.925, recent_return_above_spy: 0.125 } }
  vi.spyOn(api, 'getAccountTest').mockResolvedValue(d)
  render(<QueryClientProvider client={new QueryClient()}><AccountTestCard /></QueryClientProvider>)
  expect(await screen.findByText('No better than SPY for its risk')).toBeInTheDocument()
  const rows = within(screen.getByRole('table', { name: 'Whole-account test' })).getAllByRole('row')
  expect(rows[1]).toHaveTextContent(/This app, standard settings\s*\+14\.4%\s*0\.95\s*0\.94\s*−23\.4%/)
  expect(rows[2]).toHaveTextContent(/SPY, buy and hold\s*\+13\.8%\s*0\.77\s*1\.14\s*−33\.7%/)
  expect(screen.getByText(/Deflated Sharpe 0\.68/)).toBeInTheDocument()
  expect(screen.getByText(/21,561 skipped for lack of free cash/)).toBeInTheDocument()
  expect(screen.getByText(/profit factor 1\.37/)).toBeInTheDocument()
  expect(screen.getByText(/higher Sharpe in 62%.*between -0\.12 and 0\.80 \(90% range\) — it may be luck/)).toBeInTheDocument()
  expect(screen.getByText(/middle of 40 replays.*from 0\.74 to 1\.70.*in 93% of them, the return in 13%/)).toBeInTheDocument()
  expect(screen.getByText(/With trading costs ×2: \+19\.8% a year, Sharpe 1\.34, last 3 years 0\.98 — no longer more for its risk than SPY/)).toBeInTheDocument()
  expect(screen.getByText(/Nearby settings: 5 of 8 still had more for their risk than SPY \(fragile/)).toBeInTheDocument()
})

test('without money on signals it leaves out the luck of the order and says where the lead comes from', async () => {
  const same = { n: 1, older: { low: 1, median: 1, high: 1 }, recent: { low: 1, median: 1, high: 1 }, beat_spy_older: 1, beat_spy_recent: 1, recent_return_above_spy: 0 }
  const d = { generated: '2026-12-23', point_in_time: true, start: '2017-12-29', end: '2026-11-30', recent_from: '2023-12-23', beats_spy: true,
    deflated_sharpe: 0.76, psr: 1, trials: 101, skipped_cash: 0, taken: 0, monthly: {}, orders: same,
    rows: { 'Whole account (as configured)': row(st(0.13, 1.1, -0.213), st(0.14, 1.25, -0.11)), 'SPY buy & hold': row(st(0.137, 0.77, -0.337), st(0.172, 1.07, -0.188)) },
    curve: [], spy_curve: [], signals: { profit_factor: null, monte_carlo: { runs: 2000, median: 0, worst_5pct: 0, history: 0 } },
    above_bills: { account: { older: 0.91, recent: 0.89, all: 0.9 }, spy: { older: 0.58, recent: 0.84, all: 0.65 }, core: { older: 0.57, recent: 0.74, all: 0.63 } } } as unknown as AccountTest
  vi.spyOn(api, 'getAccountTest').mockResolvedValue(d)
  render(<QueryClientProvider client={new QueryClient()}><AccountTestCard /></QueryClientProvider>)
  expect(await screen.findByText(/lead comes from the small part in Bitcoin and Ethereum: the Core book alone had 0\.57 and 0\.74/)).toBeInTheDocument()
  for (const gone of [/luck decides/, /profit factor/, /skipped for lack/]) expect(screen.queryByText(gone)).not.toBeInTheDocument()
})
