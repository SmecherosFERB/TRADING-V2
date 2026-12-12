import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'
import * as api from '../../lib/api'
import type { AdminField } from '../../lib/types'
import { PORTFOLIOS } from '../../test/portfolios'
import { ToastProvider } from '../Toast'
import { StrategiesTab } from './StrategiesTab'

const f = (key: string, value: unknown, strategy?: string, section?: string, type: AdminField['type'] = 'float'): AdminField => ({
  key, group: strategy ?? 'General', label: key.split('.').slice(-2).join(' '), help: '', type, min: null, max: null, unit: '',
  value, default: value, overridden: false, strategy, section } as unknown as AdminField)

function fields(trendShare = 30): AdminField[] {
  const sig = (s: string, crypto: boolean) => [
    f(`strategies.${s}.enabled`, true, s, 'Strategy', 'bool'), f(`strategies.${s}.markets.stocks`, true, s, 'Strategy', 'bool'),
    f(`strategies.${s}.markets.crypto`, crypto, s, 'Strategy', 'bool'), f(`strategies.${s}.risk.per_trade_pct`, 0.5, s, 'Risk & size'),
    f(`strategies.${s}.risk.max_open_risk_pct`, 2.5, s, 'Risk & size'), f(`strategies.${s}.risk.max_positions`, 4, s, 'Risk & size', 'int'),
    f(`strategies.${s}.plan.exit_mode`, 'partial_trail', s, 'Exits', 'choice'), f(`strategies.${s}.crypto.plan.exit_mode`, 'trail_ema20', s, 'Exits', 'choice')]
  const mp = 'strategies.momentum_portfolio'
  return [
    f('odds.max_bars', 20), ...sig('pullback', false), ...sig('high52', true), ...sig('momentum_burst', true),
    f(`${mp}.enabled`, true, 'momentum_portfolio', 'Strategy', 'bool'), f(`${mp}.markets.stocks`, true, 'momentum_portfolio', 'Strategy', 'bool'),
    f(`${mp}.markets.crypto`, true, 'momentum_portfolio', 'Strategy', 'bool'),
    f(`${mp}.stocks.capital_pct`, 25, 'momentum_portfolio', 'Portfolio — stocks'), f(`${mp}.stocks.holdings`, 10, 'momentum_portfolio', 'Portfolio — stocks', 'int'),
    f(`${mp}.stocks.rebalance`, 'monthly', 'momentum_portfolio', 'Portfolio — stocks', 'choice'),
    f(`${mp}.crypto.capital_pct`, 10, 'momentum_portfolio', 'Portfolio — crypto'), f(`${mp}.crypto.holdings`, 5, 'momentum_portfolio', 'Portfolio — crypto', 'int'),
    f(`${mp}.crypto.rebalance`, 'weekly', 'momentum_portfolio', 'Portfolio — crypto', 'choice'),
    f('strategies.trend_portfolio.enabled', true, 'trend_portfolio', 'Strategy', 'bool'),
    f('strategies.trend_portfolio.capital_pct', trendShare, 'trend_portfolio', 'Portfolio'),
    f('strategies.trend_portfolio.sma_days', 200, 'trend_portfolio', 'Portfolio', 'int'),
    f('strategies.trend_portfolio.assets_stocks.SPY', true, 'trend_portfolio', 'Assets', 'bool'),
    f(`${mp}.crypto.vol_target_pct`, 60, 'momentum_portfolio', 'Portfolio — crypto'),
    f('strategies.crypto_trend.enabled', true, 'crypto_trend', 'Strategy', 'bool'),
    f('strategies.crypto_trend.capital_pct', 10, 'crypto_trend', 'Portfolio'),
    f('strategies.crypto_trend.lookback_days', 28, 'crypto_trend', 'Portfolio', 'int'),
    f('strategies.crypto_trend.assets.BTC', true, 'crypto_trend', 'Coins', 'bool'),
    f('strategies.crypto_trend.assets.ETH', true, 'crypto_trend', 'Coins', 'bool'),
  ]
}

function setup(trendShare = 30) {
  vi.spyOn(api, 'getAdminSettings').mockResolvedValue(fields(trendShare))
  vi.spyOn(api, 'getPortfolios').mockResolvedValue(PORTFOLIOS)
  const put = vi.spyOn(api, 'putAdminSettings').mockImplementation(async () => fields(trendShare))
  render(<QueryClientProvider client={new QueryClient()}><ToastProvider><MemoryRouter><StrategiesTab /></MemoryRouter></ToastProvider></QueryClientProvider>)
  return put
}

test('every strategy has its own card with its switch, numbers and our test result', async () => {
  setup()
  for (const name of ['Trend pullback', '52-week high breakout', 'Momentum burst', 'Momentum portfolio', 'Multi-asset trend', 'Fast crypto trend'])
    expect(await screen.findByRole('heading', { name })).toBeInTheDocument()
  expect(screen.getByText(/^stocks · 0.5% per trade · max 2.5% open · 4 positions/)).toBeInTheDocument()   // pullback: stocks only
  expect(screen.getByText(/stocks 25% · 10 holdings · monthly \| crypto 10% · 5 holdings · weekly · brake 60%/)).toBeInTheDocument()
  expect(screen.getByText('10% of capital · BTC + ETH · 28-day return · weekly')).toBeInTheDocument()
  expect(screen.getByText('75% of capital')).toBeInTheDocument()                          // 25 + 10 + 30 + 10 (fast crypto)
  expect(screen.getByText('≤ 7.5% at risk')).toBeInTheDocument()                          // 3 × 2.5%
  expect(screen.getByText('Crypto supported · stocks not')).toBeInTheDocument()            // momentum: half passed
  expect(screen.getAllByText('Not supported by our check')).toHaveLength(1)                 // the trend
  expect(screen.getAllByText('Supported by our check')).toHaveLength(3)                     // pullback, momentum burst, fast crypto trend
  expect(screen.getByText('Crypto supported · stocks off')).toBeInTheDocument()            // 52-week high (double-cost check)
})

test('a strategy can be switched off on its own', async () => {
  const put = setup()
  await userEvent.click(await screen.findByRole('switch', { name: 'Momentum burst on' }))
  expect(put).toHaveBeenCalledWith({ 'strategies.momentum_burst.enabled': false })
})

test('the drawer holds only that strategy’s settings, grouped by section', async () => {
  setup()
  const cards = await screen.findAllByRole('button', { name: /Settings/ })
  await userEvent.click(cards[1])                                                          // 52-week high breakout
  const drawer = await screen.findByRole('dialog', { name: '52-week high breakout — settings' })
  expect(within(drawer).getByLabelText('risk per_trade_pct')).toBeInTheDocument()
  expect(within(drawer).getByText('Risk & size')).toBeInTheDocument()
  expect(within(drawer).getByText('Exits')).toBeInTheDocument()
  expect(within(drawer).queryByLabelText('max_bars')).not.toBeInTheDocument()              // general settings stay out
  expect(within(drawer).getAllByLabelText('risk per_trade_pct')).toHaveLength(1)          // not the other strategies'
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
})

test('warns when the portfolios want more than all of the capital', async () => {
  setup(80)
  expect(await screen.findByRole('alert')).toHaveTextContent('more than 100% of your capital')
})

test('the fast crypto trend card shows its own check, not the momentum one', async () => {
  setup()
  const card = (await screen.findByRole('heading', { name: 'Fast crypto trend' })).closest('div.surface') as HTMLElement
  expect(within(card).getByText('Supported by our check')).toBeInTheDocument()
  expect(within(card).getByText(/Sharpe 1.35 \/ 0.95 vs 0.88 \/ 0.28/)).toBeInTheDocument()
  expect(within(card).queryByText(/Crypto supported · stocks not/)).not.toBeInTheDocument()
})
