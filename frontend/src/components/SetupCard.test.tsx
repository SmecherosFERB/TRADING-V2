import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { afterEach, vi } from 'vitest'
import * as api from '../lib/api'
import type { AdminField, PortfolioTrades, Settings } from '../lib/types'
import { SetupCard } from './SetupCard'
import { ToastProvider } from './Toast'

const f = (key: string, value: AdminField['value'], more: Partial<AdminField> = {}) => ({ key, value, default: value, overridden: false, ...more }) as AdminField
const FIELDS = [f('account.funds', 'us'), f('account.whole_shares', false), f('costs.per_order_usd', 0), f('account.currency', 'USD', { choices: ['USD', 'EUR', 'RON'] })]

function show(settings: Partial<Settings> = {}, holdings: unknown[] = []) {
  vi.spyOn(api, 'getSettings').mockResolvedValue({ capital: 10000, risk_pct: 1, watchlist_stocks: [], watchlist_crypto: [], setup_done: false, ...settings })
  vi.spyOn(api, 'getPortfolioTrades').mockResolvedValue({ orders: [], holdings, capital: 10000 } as unknown as PortfolioTrades)
  vi.spyOn(api, 'getAdminSettings').mockResolvedValue(FIELDS)
  const put = vi.spyOn(api, 'putAdminSettings').mockResolvedValue(FIELDS)
  const money = vi.spyOn(api, 'putSettings').mockResolvedValue({} as Settings)
  render(<QueryClientProvider client={new QueryClient()}><ToastProvider><MemoryRouter><SetupCard /></MemoryRouter></ToastProvider></QueryClientProvider>)
  return { put, money }
}

afterEach(() => vi.restoreAllMocks())

test('the answers are saved together, a comma counts as a decimal point', async () => {
  const { put, money } = show()
  const capital = await screen.findByRole('textbox', { name: /Money for the plan/ })
  await userEvent.clear(capital)
  await userEvent.type(capital, '2500')
  await userEvent.click(screen.getByRole('button', { name: 'EU or UK' }))
  await userEvent.click(screen.getByRole('button', { name: 'Whole shares only' }))
  await userEvent.clear(screen.getByRole('textbox', { name: /Smallest fee/ }))
  await userEvent.type(screen.getByRole('textbox', { name: /Smallest fee/ }), '1,5')
  await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Your currency' }), 'RON')
  await userEvent.click(screen.getByRole('button', { name: 'Save my answers' }))
  await waitFor(() => expect(money).toHaveBeenCalledWith({ capital: 2500, setup_done: true }))
  expect(put).toHaveBeenCalledWith({ 'account.funds': 'european', 'account.whole_shares': true, 'costs.per_order_usd': 1.5, 'account.currency': 'RON' })
})

test('a wrong amount is refused and nothing is saved', async () => {
  const { put, money } = show()
  await userEvent.clear(await screen.findByRole('textbox', { name: /Money for the plan/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Save my answers' }))
  expect(screen.getByRole('alert')).toHaveTextContent('above 0')
  expect(put).not.toHaveBeenCalled()
  expect(money).not.toHaveBeenCalled()
})

test('not asked again once answered, nor when trades were already confirmed', async () => {
  show({ setup_done: true })
  await waitFor(() => expect(api.getSettings).toHaveBeenCalled())
  expect(screen.queryByText(/Five questions/)).toBeNull()
  show({}, [{}])
  await new Promise((r) => setTimeout(r, 20))
  expect(screen.queryByText(/Five questions/)).toBeNull()
})
