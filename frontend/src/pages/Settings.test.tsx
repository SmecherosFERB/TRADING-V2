import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { vi } from 'vitest'
import * as api from '../lib/api'
import Settings from './Settings'
import { ToastProvider } from '../components/Toast'

function setup() {
  vi.spyOn(api, 'getSettings').mockResolvedValue({ capital: 10000, risk_pct: 1, watchlist_stocks: [], watchlist_crypto: [] })
  vi.spyOn(api, 'getEvents').mockResolvedValue([])
  vi.spyOn(api, 'getRuns').mockResolvedValue({ runs: [], running: { stocks: false, crypto: false }, sources: [] })
  const put = vi.spyOn(api, 'putSettings').mockImplementation(async (p) => ({ capital: 10000, risk_pct: 1, watchlist_stocks: [], watchlist_crypto: [], ...p }))
  render(<QueryClientProvider client={new QueryClient()}><ToastProvider><Settings /></ToastProvider></QueryClientProvider>)
  return put
}

test('rejects risk above 5%', async () => {
  const put = setup()
  const risk = await screen.findByLabelText('Risk per trade (%)')
  await userEvent.clear(risk)
  await userEvent.type(risk, '6')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(await screen.findByText('Risk must be between 0 and 5%')).toBeInTheDocument()
  expect(put).not.toHaveBeenCalled()
})

test('saves valid capital and uppercases watchlist', async () => {
  const put = setup()
  const cap = await screen.findByLabelText('Capital')
  await userEvent.clear(cap)
  await userEvent.type(cap, '5000')
  await userEvent.type(screen.getByLabelText('Crypto watchlist'), 'sol, pepe')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(put).toHaveBeenCalled())
  expect(put.mock.calls[0][0]).toMatchObject({ capital: 5000, watchlist_crypto: ['SOL', 'PEPE'] })
})

test('save errors are shown in English', async () => {
  setup().mockRejectedValue(new Error('boom'))
  const cap = await screen.findByLabelText('Capital')
  await userEvent.clear(cap)
  await userEvent.type(cap, '5000')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(await screen.findByText('Error: boom')).toBeInTheDocument()
})
