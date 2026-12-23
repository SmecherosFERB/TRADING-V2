import { render, screen, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { vi } from 'vitest'
import * as api from '../lib/api'
import { ReadinessCard } from './ReadinessCard'

test('says how far the app is from real money and lists every check with its detail', async () => {
  vi.spyOn(api, 'getReadiness').mockResolvedValue({ ready: false, passed: 3, required: 8, items: [
    { id: 'time', label: 'At least 90 days on paper', ok: false, detail: '12 days since the first fill (2026-12-11)', required: true },
    { id: 'journal', label: 'Signal journal intact', ok: true, detail: '412 entries', required: true },
    { id: 'tax', label: 'Your tax rates set', ok: false, detail: 'stocks 0%, crypto 0%', required: false }] })
  render(<QueryClientProvider client={new QueryClient()}><ReadinessCard /></QueryClientProvider>)
  expect(await screen.findByText('Keep paper trading: 3 of 8')).toBeInTheDocument()
  const list = screen.getByRole('list', { name: 'Go-live checks' })
  expect(within(list).getByText('12 days since the first fill (2026-12-11)')).toBeInTheDocument()
  expect(within(list).getByText('(information)')).toBeInTheDocument()
})
