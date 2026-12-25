import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'
import * as api from '../lib/api'
import type { Signal } from '../lib/types'
import Today from './Today'
import { ToastProvider } from '../components/Toast'
import { PORTFOLIOS } from '../test/portfolios'

vi.mock('../components/Sparkline', () => ({ Sparkline: () => <div /> }))

const sig = (id: number, symbol: string, status: string) => ({
  id, run_id: 1, market: 'stocks', symbol, setup: 'pullback', signal_date: '2026-12-01', status, score: 66,
  breakdown: {}, entry_type: 'buy_stop', entry: 10.31, stop: 8.85, target_2r: 13.23, target_3r: 14.7, qty: 10,
  risk_amount: 50, position_value: 100, odds_symbol: { n: 0, win_rate: null, avg_r: null, expectancy: null, low_sample: true, not_triggered: 0, cases: [], mc_target_first: null },
  odds_setup: { n: 1626, win_rate: 0.42, avg_r: 1.6, expectancy: 0.1, low_sample: false, not_triggered: 0, cases: [], mc_target_first: null },
  checks: {}, reasons: [], created_at: '', outcome: null, context: null, vetoed: false,
}) as unknown as Signal

function setup() {
  vi.spyOn(api, 'getRegime').mockResolvedValue({ stocks: null, crypto: null })
  vi.spyOn(api, 'getRuns').mockResolvedValue({ runs: [], running: { stocks: false, crypto: false }, sources: [] })
  vi.spyOn(api, 'getPositions').mockResolvedValue({ open: [], closed: [], summary: { n: 0, win_rate: null, avg_r: null, total_pnl: 0 }, risk: { open_risk: 0, open_risk_pct: 0, max_pct: 6, positions: 0, max_positions: 8 } })
  vi.spyOn(api, 'getSignals').mockResolvedValue([sig(1, 'ABSI', 'watch'), sig(2, 'ADSK', 'watch'), sig(3, 'NVDA', 'confirmed'), sig(4, 'ZZZ', 'no_buy')])
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><Today /></MemoryRouter></QueryClientProvider>)
}

test('phone cards next to the table, action chips with counts that filter', async () => {
  setup()
  const list = await screen.findByRole('list', { name: 'Signals list' })
  expect(within(list).getAllByRole('link')).toHaveLength(3)
  expect(within(list).getByRole('link', { name: /ABSI/ })).toHaveAttribute('href', '/signal/1')
  expect(within(list).getAllByText('10.31').length).toBeGreaterThan(0)
  const wait = screen.getByRole('button', { name: /Wait/ })
  expect(wait).toHaveTextContent('2')
  expect(screen.getByRole('button', { name: /Skip/ })).toHaveTextContent('1')
  expect(within(list).getByText(/Buy stop 10.31/)).toBeInTheDocument()
  await userEvent.click(wait)
  expect(within(screen.getByRole('list', { name: 'Signals list' })).getAllByRole('link')).toHaveLength(1)
})

test('short chip counts and filters shorts', async () => {
  vi.spyOn(api, 'getRegime').mockResolvedValue({ stocks: null, crypto: null })
  vi.spyOn(api, 'getRuns').mockResolvedValue({ runs: [], running: { stocks: false, crypto: false }, sources: [] })
  vi.spyOn(api, 'getPositions').mockResolvedValue({ open: [], closed: [], summary: { n: 0, win_rate: null, avg_r: null, total_pnl: 0 }, risk: { open_risk: 0, open_risk_pct: 0, max_pct: 6, positions: 0, max_positions: 8 } })
  const short = { ...sig(9, 'SHRT', 'confirmed'), direction: 'short', action_now: { action: 'short', qty: 8, risk_amount: 24, reasons: [] } } as unknown as Signal
  vi.spyOn(api, 'getSignals').mockResolvedValue([sig(1, 'ABSI', 'watch'), short])
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><Today /></MemoryRouter></QueryClientProvider>)
  const list = await screen.findByRole('list', { name: 'Signals list' })
  expect(screen.getByRole('button', { name: /Short/ })).toHaveTextContent('1')
  expect(within(list).getByText(/Sell short/)).toBeInTheDocument()
})

test('explains when the market regime pauses longs and can show the blocked signals', async () => {
  const blocked = (id: number, symbol: string) => ({ ...sig(id, symbol, 'no_buy'), market: 'crypto', action: 'skip',
    reasons: ['Market regime does not allow new entries'] }) as unknown as Signal
  vi.spyOn(api, 'getRegime').mockResolvedValue({ stocks: null, crypto: { market: 'crypto', as_of: '2026-12-03', score: 11,
    zone: 'Risk-off', exposure_ceiling: 0, entries: 'no', confidence: 'low', components: {} } } as never)
  vi.spyOn(api, 'getRuns').mockResolvedValue({ runs: [], running: { stocks: false, crypto: false }, sources: [] })
  vi.spyOn(api, 'getPositions').mockResolvedValue({ open: [], closed: [], summary: { n: 0, win_rate: null, avg_r: null, total_pnl: 0 }, risk: { open_risk: 0, open_risk_pct: 0, max_pct: 6, positions: 0, max_positions: 8 } })
  vi.spyOn(api, 'getSignals').mockResolvedValue([blocked(1, 'SOL'), blocked(2, 'NEAR')])
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><Today /></MemoryRouter></QueryClientProvider>)
  await screen.findByText('Your plan for today')
  expect(screen.queryByRole('status', { name: 'Crypto longs paused' })).not.toBeInTheDocument()   // only under Details
  await userEvent.click(await screen.findByRole('button', { name: /Crypto regime: Risk-off/ }))
  const note = await screen.findByRole('status', { name: 'Crypto longs paused' })
  expect(within(note).getByText(/Risk-off \(score 11\)/)).toBeInTheDocument()
  expect(within(note).getByText(/2 setups fired today/)).toBeInTheDocument()
  await userEvent.click(within(note).getByRole('button', { name: 'Show the 2 blocked signals' }))
  expect(within(screen.getByRole('list', { name: 'Signals list' })).getAllByRole('link')).toHaveLength(2)
})


test('the momentum, core and trend portfolios show what to hold, and a News button sits next to the signal filters', async () => {
  vi.spyOn(api, 'getPortfolios').mockResolvedValue(PORTFOLIOS)
  setup()
  expect(await screen.findByRole('link', { name: 'Look up' })).toHaveAttribute('href', '/look')
  const holdings = await screen.findByRole('table', { name: 'Momentum Stocks holdings' })
  expect(within(holdings).getByText('NVDA')).toBeInTheDocument()
  expect(screen.getByText(/In cash: the market is below its 200-day average/)).toBeInTheDocument()   // crypto
  const core = screen.getByRole('table', { name: 'Core book assets' })
  expect(within(core).getByRole('row', { name: /GLD ?Gold.*10\.0% 3 of 4 \$3,000/ })).toBeInTheDocument()
  expect(within(core).getByRole('row', { name: /BIL ?T-bills.*50\.0% — \$15,000/ })).toBeInTheDocument()
  expect(screen.getByText('Not held, trend down: TLT.')).toBeInTheDocument()
  await userEvent.click(screen.getByText('How it did over 40 years'))
  const long = screen.getByRole('table', { name: 'Since 1987' })
  expect(within(long).getByRole('row', { name: /Core book \+8\.5% −16\.9%/ })).toBeInTheDocument()
  expect(within(long).getByRole('row', { name: /60% stocks, 40% bonds \+8\.9% −30\.0%/ })).toBeInTheDocument()
  expect(screen.getByText('At today’s close the next check would change GLD to 15.0%.')).toBeInTheDocument()   // SPY: inside the band
  expect(screen.getAllByText('Not supported by our check').length).toBeGreaterThan(0)
  expect(screen.getAllByText('Supported by our check')).toHaveLength(3)        // momentum crypto, Core book, fast crypto trend
  const fast = screen.getByRole('table', { name: 'Fast crypto trend coins' })
  await userEvent.click(screen.getByText('The same rule on 388 other coins'))
  expect(within(screen.getByRole('table', { name: 'Since 2019' })).getByRole('row', { name: /Always held −18\.5% −97\.7%/ })).toBeInTheDocument()
  expect(within(fast).getAllByText('Held')).toHaveLength(1)                     // BTC; ETH in cash
  expect(screen.getByText(/ETH's 28-day return turned positive/)).toBeInTheDocument()
  expect(screen.getByText((_, el) => el?.tagName === 'P' && /^Live since Oct 1: \+4\.2% vs SPY \+1\.8% · too early to judge$/.test(el.textContent ?? ''))).toBeInTheDocument()
  expect(screen.getAllByText('Live tracking starts with the next run.').length).toBeGreaterThan(0)
})


test('the signals list shows the full name under the ticker', async () => {
  vi.spyOn(api, 'getRegime').mockResolvedValue({ stocks: null, crypto: null })
  vi.spyOn(api, 'getRuns').mockResolvedValue({ runs: [], running: { stocks: false, crypto: false }, sources: [] })
  vi.spyOn(api, 'getPositions').mockResolvedValue({ open: [], closed: [], summary: { n: 0, win_rate: null, avg_r: null, total_pnl: 0 }, risk: { open_risk: 0, open_risk_pct: 0, max_pct: 6, positions: 0, max_positions: 8 } })
  vi.spyOn(api, 'getSignals').mockResolvedValue([{ ...sig(1, 'ATRC', 'watch'), name: 'AtriCure, Inc.' } as Signal])
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><Today /></MemoryRouter></QueryClientProvider>)
  const list = await screen.findByRole('list', { name: 'Signals list' })
  expect(within(list).getByText(/AtriCure, Inc\./)).toBeInTheDocument()
})

test('one row per stock: a second setup on the same symbol is listed inside the row, not as a duplicate', async () => {
  vi.spyOn(api, 'getRegime').mockResolvedValue({ stocks: null, crypto: null })
  vi.spyOn(api, 'getRuns').mockResolvedValue({ runs: [], running: { stocks: false, crypto: false }, sources: [] })
  vi.spyOn(api, 'getPositions').mockResolvedValue({ open: [], closed: [], summary: { n: 0, win_rate: null, avg_r: null, total_pnl: 0 }, risk: { open_risk: 0, open_risk_pct: 0, max_pct: 6, positions: 0, max_positions: 8 } })
  vi.spyOn(api, 'getSignals').mockResolvedValue([
    { ...sig(1, 'ETON', 'watch'), setup: 'pullback', score: 60 } as Signal,
    { ...sig(2, 'ETON', 'confirmed'), setup: 'vcp', score: 71 } as Signal,
    sig(3, 'NVDA', 'watch'),
  ])
  vi.spyOn(api, 'getPortfolios').mockResolvedValue({ ...PORTFOLIOS, momentum: { ...PORTFOLIOS.momentum,
    stocks: { ...PORTFOLIOS.momentum.stocks, enabled: false }, crypto: { ...PORTFOLIOS.momentum.crypto, enabled: false } },
    core: { ...PORTFOLIOS.core, enabled: false } })
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><Today /></MemoryRouter></QueryClientProvider>)
  const list = await screen.findByRole('list', { name: 'Signals list' })
  expect(within(list).getAllByRole('listitem')).toHaveLength(2)                // ETON once, NVDA
  const eton = within(list).getAllByRole('listitem')[0]
  expect(within(eton).getByRole('link', { name: /ETON/ })).toHaveAttribute('href', '/signal/2')   // the BUY setup leads
  expect(within(eton).getByRole('link', { name: /also: Trend pullback/i })).toHaveAttribute('href', '/signal/1')
  expect(screen.getByText('Signals (2)')).toBeInTheDocument()
  const table = screen.getByRole('table', { name: 'Signals' })
  expect(within(table).getAllByText('ETON')).toHaveLength(1)
  expect(within(table).getByRole('link', { name: /also: Trend pullback/i })).toHaveAttribute('href', '/signal/1')
})

test('a long list of watch-only signals is folded, one with a real signal is not', async () => {
  const watch = (id: number) => ({ ...sig(id, `W${id}`, 'watch'), action_now: { action: 'wait', qty: 0, risk_amount: 0, reasons: [], watch_only: true } }) as unknown as Signal
  setup()
  vi.spyOn(api, 'getSignals').mockResolvedValue(Array.from({ length: 30 }, (_, i) => watch(i + 1)))
  const { unmount } = render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><Today /></MemoryRouter></QueryClientProvider>)
  await userEvent.click(await screen.findByRole('button', { name: 'Show all 30' }))
  expect(screen.queryByRole('button', { name: 'Show all 30' })).toBeNull()
  unmount()
  vi.spyOn(api, 'getSignals').mockResolvedValue([sig(99, 'REAL', 'confirmed'), ...Array.from({ length: 30 }, (_, i) => watch(i + 1))])
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><Today /></MemoryRouter></QueryClientProvider>)
  expect((await screen.findAllByText('W30')).length).toBeGreaterThan(0)
})


test('a new installation shows the first download, not an empty plan, until both markets are done', async () => {
  vi.spyOn(api, 'getRegime').mockResolvedValue({ stocks: null, crypto: null })
  vi.spyOn(api, 'getPositions').mockResolvedValue({ open: [], closed: [], summary: { n: 0, win_rate: null, avg_r: null, total_pnl: 0 }, risk: { open_risk: 0, open_risk_pct: 0, max_pct: 6, positions: 0, max_positions: 8 } })
  vi.spyOn(api, 'getSignals').mockResolvedValue([sig(1, 'SOL', 'no_buy')])
  const done = { id: 1, market: 'crypto' as const, status: 'ok' as const, summary: {}, started_at: '', finished_at: '', session_date: '2026-12-23' }
  vi.spyOn(api, 'getRuns').mockResolvedValue({ runs: [done], running: { stocks: true, crypto: false }, progress: { stocks: { done: 5, total: 10 } }, sources: [] })
  render(<QueryClientProvider client={new QueryClient()}><ToastProvider><MemoryRouter><Today /></MemoryRouter></ToastProvider></QueryClientProvider>)
  expect(await screen.findByRole('region', { name: 'First download' })).toHaveTextContent('5 of 10')
  expect(screen.queryByText(/Nothing to do today/)).toBeNull()
})

test('the list of trades is there as soon as the funds have prices, while the rest is still downloading', async () => {
  vi.spyOn(api, 'getRegime').mockResolvedValue({ stocks: null, crypto: null })
  vi.spyOn(api, 'getPositions').mockResolvedValue({ open: [], closed: [], summary: { n: 0, win_rate: null, avg_r: null, total_pnl: 0 }, risk: { open_risk: 0, open_risk_pct: 0, max_pct: 6, positions: 0, max_positions: 8 } })
  vi.spyOn(api, 'getSignals').mockResolvedValue([])
  vi.spyOn(api, 'getRuns').mockResolvedValue({ runs: [], running: { stocks: true, crypto: true }, progress: { stocks: { done: 40, total: 1790 } }, sources: [] })
  const order = { key: 'core_book', portfolio: 'Core book', symbol: 'SPY', market: 'stocks' as const, side: 'buy' as const, qty: 4.5, price: 700, amount: 3150, rebalance: '2026-12-24', live_at: null }
  vi.spyOn(api, 'getPortfolioTrades').mockResolvedValue({ orders: [order], holdings: [], capital: 10000 })
  render(<QueryClientProvider client={new QueryClient()}><ToastProvider><MemoryRouter><Today /></MemoryRouter></ToastProvider></QueryClientProvider>)
  expect(await screen.findByRole('table', { name: 'Trades to place' })).toHaveTextContent(/Buy SPY/)
  expect(screen.getByRole('region', { name: 'First download' })).toHaveTextContent('40 of 1790')
})
