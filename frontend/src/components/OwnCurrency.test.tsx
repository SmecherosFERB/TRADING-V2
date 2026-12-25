import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { afterEach, vi } from 'vitest'
import * as api from '../lib/api'
import type { AccountEquity } from '../lib/types'
import { OwnCurrency } from './OwnCurrency'
import { ToastProvider } from './Toast'

const show = (d: Partial<AccountEquity>) => render(
  <QueryClientProvider client={new QueryClient()}><ToastProvider><OwnCurrency d={{ total_pct: 1, ...d } as AccountEquity} /></ToastProvider></QueryClientProvider>)
afterEach(() => vi.restoreAllMocks())

test('nothing chosen: says why it matters, and saves the choice', async () => {
  const put = vi.spyOn(api, 'putAdminSettings').mockResolvedValue({} as never)
  show({ currency: 'USD', own: null })
  await userEvent.click(screen.getByText('In your own currency'))
  await userEvent.selectOptions(screen.getByLabelText('The money you live on'), 'RON')
  expect(put).toHaveBeenCalledWith({ 'account.currency': 'RON' })
})

test('splits the result into the investments and the dollar', async () => {
  show({ currency: 'RON', own: { currency: 'RON', rate: 5, rate_on: '2026-12-24', value: 50500, profit: -1500, return_pct: -2.9, dollar_pct: -3.9 } })
  await userEvent.click(screen.getByText('In your own currency'))
  expect(screen.getByText(/Since your first trade/)).toHaveTextContent(/−RON\s1,500 \(−2\.9%\)\. Your investments made \+1\.0% in dollars, and the dollar itself moved −3\.9%/)
  expect(screen.getByText(/Since 2005 the Core book/)).toBeInTheDocument()
})
