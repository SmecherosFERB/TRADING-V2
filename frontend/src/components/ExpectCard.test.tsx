import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, expect, it, vi } from 'vitest'
import { ExpectCard } from './ExpectCard'
import * as api from '../lib/api'

const range = { bad: 46600, middle: 58885, good: 74027, lose: 0.002, drop: -0.104, drop_bad: -0.171 }
const spy = { bad: 41180, middle: 68052, good: 104319, lose: 0.041, drop: -0.283, drop_bad: -0.467 }

beforeEach(() => {
  vi.spyOn(api, 'getAccountEquity').mockResolvedValue({ value: 12345.6 } as never)
  vi.spyOn(api, 'getPortfolios').mockResolvedValue({ core: { enabled: true, market_pct: 0 } } as never)
  vi.spyOn(api, 'getExpect').mockResolvedValue({ years: 10, paid: 34000, bills: 44238, bills_pct: 4, from: '1987-06', to: '2026-11', plan: range, spy })
})
const show = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><ExpectCard /></QueryClientProvider>)

it('starts from the account’s value and says first where SPY is better', async () => {
  show()
  expect(await screen.findByText(/In the middle case SPY ends \$9,167 ahead of this plan\. In a bad one the plan ends \$5,420 ahead/)).toBeInTheDocument()
  expect(api.getExpect).toHaveBeenCalledWith(12346, 100, 10, 0)
  expect(screen.getByText(/You put in \$34,000/)).toBeInTheDocument()
  expect(screen.getByText(/Almost no future ends below/)).toBeInTheDocument()
})

it('asks again with other amounts, and never with nonsense', async () => {
  show()
  const start = await screen.findByLabelText(/Start with/)
  await screen.findByText(/You put in/)
  await userEvent.clear(start)
  await userEvent.type(start, 'abc')
  expect(await screen.findByText(/Enter an amount/)).toBeInTheDocument()
  await userEvent.clear(start)
  await userEvent.type(start, '5,000')
  await userEvent.click(screen.getByRole('button', { name: '20' }))
  await vi.waitFor(() => expect(api.getExpect).toHaveBeenCalledWith(5000, 100, 20, 0))
  expect(vi.mocked(api.getExpect).mock.calls.every(([a, b]) => Number.isFinite(a) && Number.isFinite(b))).toBe(true)
})

it('shows what keeping a part in SPY changes, and changes the plan only when asked', async () => {
  const put = vi.spyOn(api, 'putAdminSettings').mockResolvedValue([])
  show()
  await screen.findByText(/You put in/)
  expect(screen.queryByRole('button', { name: /in my plan/ })).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: '50%' }))
  await vi.waitFor(() => expect(api.getExpect).toHaveBeenCalledWith(12346, 100, 10, 50))
  expect(put).not.toHaveBeenCalled()
  await userEvent.click(screen.getByRole('button', { name: 'Use 50% in my plan' }))
  expect(put).toHaveBeenCalledWith({ 'strategies.core_book.market_pct': 50 })
})
