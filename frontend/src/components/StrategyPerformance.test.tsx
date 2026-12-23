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

test('a strategy paused by the health check says so, with its live and backtest numbers', async () => {
  const h = (status: 'ok' | 'paused' | 'too_early', live: number | null, n: number) => ({ status, n, live_r: live, backtest_r: 0.056,
    reason: status === 'paused' ? 'Paused by the health check: …' : null, pause_on: true })
  vi.spyOn(api, 'getStrategyPerformance').mockResolvedValue({ min_trades: 20, min_days: 90, strategies: [
    { id: 'pullback', name: 'Trend pullback', kind: 'signals', enabled: true, verdict: 'losing',
      live: { n: 40, wins: 5, win_rate: 0.125, expectancy: -0.5, avg_r: 1, total_r: -20, max_drawdown_r: -20, open: 0, first_signal: '2026-11-02', points: [] },
      health: { stocks: h('paused', -0.5, 40), crypto: h('too_early', null, 0) } },
    { id: 'core_book', name: 'Core book', kind: 'portfolio', enabled: true, verdict: 'behind', warning: 'Warning: behind its benchmark …',
      live: { started_on: '2026-01-02', decisions: 11, days: 340, verdict: 'behind', total_return: -0.2, benchmark_return: 0.1, max_drawdown: -0.25,
        benchmark: 'equal-weight buy & hold', points: [], benchmark_points: [], holdings: {} } }] })
  render(<QueryClientProvider client={new QueryClient()}><StrategyPerformance /></QueryClientProvider>)
  expect(await screen.findByText('Paused on stocks: live −0.50R vs +0.06R backtest')).toBeInTheDocument()
  expect(screen.getByText('Warning: behind its benchmark …')).toBeInTheDocument()
})

test('signals next to random picks, and all portfolios together next to SPY', async () => {
  const bt = { n: 14106, signal_r: 0.079, random_r: 0.099, t: -2.2 }
  const early = { live: { n: 12, signal_r: 0.1, random_r: 0.2, t: -0.3, verdict: 'too_early' as const }, backtest: bt, money: false, needed: 100 }
  const beats = { live: { n: 140, signal_r: 0.31, random_r: 0.05, t: 2.4, verdict: 'beats_chance' as const }, backtest: bt, money: false, needed: 100 }
  const core = portfolio('core_book', 'Core book', 'ahead', 0.04, 0.02)
  vi.spyOn(api, 'getStrategyPerformance').mockResolvedValue({ min_trades: 20, min_days: 90,
    account: { ...(core.live as object), total_return: 0.061, benchmark_return: 0.045, verdict: 'ahead' } as never,
    strategies: [{ ...signals('momentum_burst', 'Momentum burst', 24, 6.5, 'making_money'), money: false, chance: { stocks: early, crypto: beats } }] })
  render(<QueryClientProvider client={new QueryClient()}><StrategyPerformance /></QueryClientProvider>)
  expect(await screen.findByText('Stocks, backtest: +0.08R a trade, random picks +0.10R (live: 12 of 100 trades)')).toBeInTheDocument()
  expect(screen.getByText(/Crypto, live: \+0\.31R a trade, random picks \+0\.05R: it beats chance\. You could put money on it/)).toBeInTheDocument()
  expect(screen.getByText('Watch only')).toBeInTheDocument()
  expect(screen.getByText('Up on paper')).toBeInTheDocument()   // no money on it, so it can't be making any
  expect(screen.queryByText('Making money')).not.toBeInTheDocument()
  expect(screen.getByText('+6.1%')).toBeInTheDocument()
  expect(screen.getByText('SPY +4.5%')).toBeInTheDocument()
})
