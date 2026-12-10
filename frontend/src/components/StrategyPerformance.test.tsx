import { render, screen, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { vi } from 'vitest'
import * as api from '../lib/api'
import type { StrategyPerf } from '../lib/types'
import { StrategyPerformance } from './StrategyPerformance'

const signals = (id: string, name: string, n: number, totalR: number, verdict: StrategyPerf['verdict'], enabled = true): StrategyPerf => ({
  id, name, kind: 'signals', enabled, verdict,
  live: { n, wins: Math.round(n / 2), win_rate: n ? 0.45 : null, expectancy: n ? totalR / n : null, avg_r: null, total_r: totalR,
    max_drawdown_r: -3, open: 2, first_signal: n ? '2026-12-01' : null, points: n ? [{ date: '2026-12-02', cum_r: 1 }, { date: '2026-12-05', cum_r: totalR }] : [] },
  positions: { n: n ? 3 : 0, win_rate: null, avg_r: null, total_pnl: 120 },
})
const portfolio = (id: string, name: string, verdict: StrategyPerf['verdict'], ret: number, bench: number): StrategyPerf => ({
  id, name, kind: 'portfolio', enabled: true, verdict,
  live: { started_on: '2026-08-31', decisions: 4, days: 101, verdict: verdict as never, total_return: ret, benchmark_return: bench, max_drawdown: -0.08,
    benchmark: 'SPY', points: [{ date: '2026-08-31', value: 1 }, { date: '2026-12-09', value: 1 + ret }],
    benchmark_points: [{ date: '2026-08-31', value: 1 }, { date: '2026-12-09', value: 1 + bench }], holdings: {} },
})

test('every strategy side by side, judged only with enough live results', async () => {
  vi.spyOn(api, 'getStrategyPerformance').mockResolvedValue({ min_trades: 20, min_days: 90, strategies: [
    signals('momentum_burst', 'Momentum burst', 24, 6.5, 'making_money'),
    signals('pullback', 'Trend pullback', 5, -1.2, 'too_early'),
    signals('high52', '52-week high breakout', 0, 0, 'not_started', false),
    portfolio('momentum_portfolio:stocks', 'Momentum portfolio — stocks', 'behind', 0.031, 0.052),
  ] })
  render(<QueryClientProvider client={new QueryClient()}><StrategyPerformance /></QueryClientProvider>)
  const table = await screen.findByRole('table', { name: 'Strategies live results' })
  const row = (name: string) => within(table).getByText(name).closest('tr')!
  expect(within(row('Momentum burst')).getByText('Making money')).toBeInTheDocument()
  expect(within(row('Momentum burst')).getByText('+6.50R')).toBeInTheDocument()
  expect(within(row('Trend pullback')).getByText('Too early to judge')).toBeInTheDocument()
  expect(within(row('52-week high breakout')).getByText('No live results yet')).toBeInTheDocument()
  expect(within(row('52-week high breakout')).getByText('off')).toBeInTheDocument()
  expect(within(row('52-week high breakout')).queryByText('+0.00R')).not.toBeInTheDocument()   // no trades: a dash, not zero
  const p = row('Momentum portfolio — stocks')
  expect(within(p).getByText('+3.1%')).toBeInTheDocument()
  expect(within(p).getByText('SPY +5.2%')).toBeInTheDocument()
  expect(within(p).getByText('Behind its benchmark')).toBeInTheDocument()
  expect(within(p).getByRole('img', { name: 'Momentum portfolio — stocks live results' })).toBeInTheDocument()
})
