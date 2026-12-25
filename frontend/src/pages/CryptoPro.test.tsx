import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'
import * as api from '../lib/api'
import CryptoPro from './CryptoPro'
import { ToastProvider } from '../components/Toast'

const BOT = { id: 'b1', name: 'Scalper', preset: 'default', enabled: true, created_at: '', coin: 'BTCUSDT', tf: '5m', running: true,
  balance: 1200, position: null, brain: { alive: false, seconds_ago: null, last_seen: null, info: null },
  stats: { n: 25, win_rate: 0.4, breakeven_win_rate: 0.6, total_pnl: -50, expectancy: -2, profit_factor: 0.7, max_drawdown: -80, total_fees: 9 } }
const wrap = (url = '/pro?bot=b1', bots: unknown[] = [BOT], enabled = true) => {
  vi.spyOn(api, 'getProBots').mockResolvedValue(bots as never)
  vi.spyOn(api, 'getProEnabled').mockResolvedValue({ enabled })
  return render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <ToastProvider><MemoryRouter initialEntries={[url]}><CryptoPro /></MemoryRouter></ToastProvider></QueryClientProvider>)
}

test('runs the separate app in its own frame and lists every saved trade from its own database', async () => {
  vi.spyOn(api, 'getProTrades').mockResolvedValue({
    stats: { n: 2, wins: 1, win_rate: 0.5, total_pnl: 3.5, avg_pnl: 1.75, max_drawdown: -2, profit_factor: 2.75 },
    trades: [
      { id: 'p2', symbol: 'ETHUSDT', interval: '5m', direction: -1, leverage: 40, entry_price: 3000, exit_price: 2990, entry_time: 1764900000000, exit_time: 1764903600000, reason: 'TP2', trade_pnl: 5.5, pnl_pct: 55, manual: 0 },
      { id: 'p1', symbol: 'BTCUSDT', interval: '1m', direction: 1, leverage: 40, entry_price: 90000, exit_price: 89900, entry_time: 1764800000000, exit_time: 1764801000000, reason: 'SL', trade_pnl: -2, pnl_pct: -20, manual: 1 },
    ],
  } as never)
  wrap()
  await userEvent.click(await screen.findByRole('tab', { name: 'Saved trades' }))
  const table = await screen.findByRole('table', { name: 'Crypto Pro trades' })
  expect(within(table).getAllByRole('row')).toHaveLength(3)
  expect(within(table).getByText('ETHUSDT')).toBeInTheDocument()
  expect(within(table).getByText('Short')).toBeInTheDocument()
  expect(screen.getByText(/2 trades · 50% wins · P&L \+3\.50/)).toBeInTheDocument()
})


test('shows whether the always-on brain is running', async () => {
  vi.spyOn(api, 'getProBrain').mockResolvedValue({ alive: true, seconds_ago: 6, last_seen: '', info: { coin: 'ETHUSDT', tf: '5m', leverage: 12, autoTrade: true, balance: 1000, position: null, running: true } } as never)
  wrap()
  expect(await screen.findByText(/Always-on brain: running · ETHUSDT 5m · 12× · auto-trade on · last heartbeat 6s ago/)).toBeInTheDocument()
})

test('says when the brain is not running', async () => {
  vi.spyOn(api, 'getProBrain').mockResolvedValue({ alive: false, seconds_ago: null, last_seen: null, info: null } as never)
  wrap()
  expect(await screen.findByText(/Always-on brain: not running/)).toBeInTheDocument()
})

const row = (key: string, n: number, extra = {}) => ({ key, n, wins: 0, win_rate: 0.5, total_pnl: 1, avg_pnl: 0.1, expectancy: 0.1,
  avg_win: 1, avg_loss: 1, breakeven_win_rate: 0.5, profit_factor: 1, avg_r: 0.2, n_r: n, small: n < 20, ...extra })
const breakdown = (summary = {}) => ({
  small_sample: 20,
  summary: { n: 40, wins: 19, win_rate: 0.475, total_pnl: -12.5, avg_pnl: -0.31, expectancy: -0.31, avg_win: 2, avg_loss: 3.26,
    breakeven_win_rate: 0.62, profit_factor: 0.8, avg_r: -0.12, n_r: 40, total_fees: 9.4, max_drawdown: -20, ...summary },
  groups: { coin: [row('ETH', 30, { total_pnl: 8 }), row('SOL', 10, { total_pnl: -20.5 })], side: [row('Long', 40)], hour: [row('00–04', 40)],
    reason: [row('SL', 40)], confidence: [row('55–65%', 40)], regime: [row('Risk-off', 40)], mode: [row('Multi-coin scan', 40)] },
})

test('stats tab says honestly whether the win rate beats the break-even win rate', async () => {
  vi.spyOn(api, 'getProBreakdown').mockResolvedValue(breakdown() as never)
  wrap()
  await userEvent.click(await screen.findByRole('tab', { name: 'Stats' }))
  expect(await screen.findByText(/Losing money: 48% wins, but this payoff needs 62% to break even/)).toBeInTheDocument()
  expect(screen.getByText('$9.40')).toBeInTheDocument()            // fees paid
  const coins = screen.getByRole('table', { name: 'By coin' })
  expect(within(coins).getByText('ETH')).toBeInTheDocument()
  expect(within(coins).getByText(/few trades/)).toBeInTheDocument() // SOL: 10 trades, too few to judge
  for (const t of ['By side', 'By time of day', 'By exit reason', 'By signal confidence', 'By market regime', 'By how it opened'])
    expect(screen.getByRole('table', { name: t })).toBeInTheDocument()
})

test('stats tab waits for enough trades before judging', async () => {
  vi.spyOn(api, 'getProBreakdown').mockResolvedValue(breakdown({ n: 7, win_rate: 0.7 }) as never)
  wrap()
  await userEvent.click(await screen.findByRole('tab', { name: 'Stats' }))
  expect(await screen.findByText(/Too few trades to judge yet: 7 of 20/)).toBeInTheDocument()
})

test('stats tab says when the strategy is above break-even', async () => {
  vi.spyOn(api, 'getProBreakdown').mockResolvedValue(breakdown({ win_rate: 0.66, total_pnl: 30 }) as never)
  wrap()
  await userEvent.click(await screen.findByRole('tab', { name: 'Stats' }))
  expect(await screen.findByText(/Above break-even: 66% wins vs 62% needed/)).toBeInTheDocument()
})

test('says where to switch Crypto Pro back on when it is off', async () => {
  wrap('/pro?bot=b1', [BOT], false)
  expect(await screen.findByText('Crypto Pro is switched off')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: /Admin → Connections/ })).toHaveAttribute('href', '/admin?tab=connections')
  expect(screen.queryByRole('tab', { name: 'Stats' })).not.toBeInTheDocument()
})


test('no bots yet: the page offers to create one from a preset', async () => {
  vi.spyOn(api, 'getProPresets').mockResolvedValue([
    { id: 'default', label: 'Default', description: 'Crypto Pro as it ships', coin: 'BTCUSDT', tf: '5m', start_balance: 1000 },
    { id: 'gold_ma', label: 'Gold MA 20/60', description: 'NOT supported by our check', coin: 'XAUUSD', tf: '15m', start_balance: 10000 },
  ])
  const create = vi.spyOn(api, 'createProBot').mockResolvedValue({ ...BOT, id: 'gold-1', name: 'Gold' } as never)
  wrap('/pro', [])
  expect(await screen.findByText('New bot')).toBeInTheDocument()
  expect(await screen.findByText(/NOT supported by our check/)).toBeInTheDocument()
  await userEvent.type(screen.getByPlaceholderText('e.g. Bitcoin slow trend'), 'Gold')
  await userEvent.click(screen.getByText('Gold MA 20/60'))
  await userEvent.click(screen.getByRole('button', { name: 'Create bot' }))
  expect(create).toHaveBeenCalledWith({ name: 'Gold', preset: 'gold_ma' })
})

test('all bots side by side, and each bot can be opened', async () => {
  wrap('/pro')
  const table = await screen.findByRole('table', { name: 'All bots' })
  expect(within(table).getByText('Scalper')).toBeInTheDocument()
  expect(within(table).getByText('40% / 60%')).toBeInTheDocument()      // below the break-even win rate
  expect(within(table).getByText('Only while open')).toBeInTheDocument()
  await userEvent.click(within(table).getByText('Scalper'))
  expect(await screen.findByRole('tab', { name: 'Stats' })).toBeInTheDocument()
})

test('a bot can be paused and deleted', async () => {
  const patch = vi.spyOn(api, 'patchProBot').mockResolvedValue({ ...BOT, enabled: false } as never)
  const del = vi.spyOn(api, 'deleteProBot').mockResolvedValue({ deleted: 'b1' })
  vi.spyOn(window, 'confirm').mockReturnValue(true)
  wrap()
  await userEvent.click(await screen.findByRole('button', { name: 'Pause bot' }))
  expect(patch).toHaveBeenCalledWith('b1', { enabled: false })
  await userEvent.click(screen.getByRole('button', { name: 'Delete bot' }))
  expect(del).toHaveBeenCalledWith('b1')
})

test('says what the default rules did on real prices, before a bot is created', async () => {
  const part = { trades: 127636, win_rate: 0.425, avg_pct_of_notional: -0.1076, avg_pct_of_balance: -4.03, t: -43 }
  vi.spyOn(api, 'getProTest').mockResolvedValue({ made: '2026-12-24', from: '2024-01', to: '2026-11', coins: ['BTC', 'ETH'], passes: false,
    timeframes: { '5m': { all: part, to_2025: part, '2026': part, no_costs: { ...part, avg_pct_of_notional: 0.003 },
      days_to_half: { median: 0.6, never_pct: 0 }, days_to_tenth: { median: 2, never_pct: 0 } } } })
  wrap('/pro', [])
  expect(await screen.findByText('The default rules lose money')).toBeInTheDocument()
  expect(screen.getByText(/from January 2024 to November 2026, with 2 coins and 127,636 trades/)).toBeInTheDocument()
  expect(screen.getByText(/down to \$500 within a day and to \$100 after 2 days/)).toBeInTheDocument()
  expect(screen.getByText(/average trade made \+0\.003%/)).toBeInTheDocument()
})
