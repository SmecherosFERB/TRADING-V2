import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { vi } from 'vitest'
import * as api from '../lib/api'
import { BuyForm } from './BuyForm'
import { ToastProvider } from './Toast'
import type { Signal } from '../lib/types'

test('prefilled from the plan and posts the position', async () => {
  const add = vi.spyOn(api, 'addPosition').mockResolvedValue({} as never)
  const s = { id: 7, entry: 10.31, qty: 34, market: 'stocks', action_now: { action: 'buy', qty: 30, risk_amount: 40, reasons: [] } } as unknown as Signal
  render(<QueryClientProvider client={new QueryClient()}><ToastProvider><BuyForm signal={s} today="2026-12-03" /></ToastProvider></QueryClientProvider>)
  await userEvent.click(screen.getByRole('button', { name: 'I bought this' }))
  expect(screen.getByLabelText('Entry price')).toHaveValue('10.31')
  expect(screen.getByLabelText('Quantity')).toHaveValue('30')
  await userEvent.clear(screen.getByLabelText('Entry price'))
  await userEvent.type(screen.getByLabelText('Entry price'), '10.4')
  await userEvent.click(screen.getByRole('button', { name: 'Save position' }))
  await waitFor(() => expect(add).toHaveBeenCalledWith({ signal_id: 7, entry: 10.4, qty: 30, opened_at: '2026-12-03' }))
})

test('shorts say "I shorted this"', async () => {
  const s = { id: 8, entry: 50, qty: 10, market: 'stocks', direction: 'short', action_now: { action: 'short', qty: 8, risk_amount: 24, reasons: [] } } as unknown as Signal
  render(<QueryClientProvider client={new QueryClient()}><ToastProvider><BuyForm signal={s} today="2026-12-04" /></ToastProvider></QueryClientProvider>)
  expect(screen.getByRole('button', { name: 'I shorted this' })).toBeInTheDocument()
})
