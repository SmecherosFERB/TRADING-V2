import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { vi } from 'vitest'
import * as api from '../lib/api'
import Settings from './Settings'

function setup() {
  vi.spyOn(api, 'getSettings').mockResolvedValue({ capital: 10000, risk_pct: 1, watchlist_stocks: [], watchlist_crypto: [] })
  vi.spyOn(api, 'getRuns').mockResolvedValue({ runs: [], running: { stocks: false, crypto: false }, sources: [] })
  const put = vi.spyOn(api, 'putSettings').mockImplementation(async (p) => ({ capital: 10000, risk_pct: 1, watchlist_stocks: [], watchlist_crypto: [], ...p }))
  render(<QueryClientProvider client={new QueryClient()}><Settings /></QueryClientProvider>)
  return put
}

test('rejects risk above 5%', async () => {
  const put = setup()
  const risk = await screen.findByLabelText('Risc pe trade (%)')
  await userEvent.clear(risk)
  await userEvent.type(risk, '6')
  await userEvent.click(screen.getByRole('button', { name: 'Salvează' }))
  expect(await screen.findByText('Riscul trebuie să fie între 0 și 5%')).toBeInTheDocument()
  expect(put).not.toHaveBeenCalled()
})

test('saves valid capital and uppercases watchlist', async () => {
  const put = setup()
  const cap = await screen.findByLabelText('Capital')
  await userEvent.clear(cap)
  await userEvent.type(cap, '5000')
  await userEvent.type(screen.getByLabelText('Watchlist crypto'), 'sol, pepe')
  await userEvent.click(screen.getByRole('button', { name: 'Salvează' }))
  await waitFor(() => expect(put).toHaveBeenCalled())
  expect(put.mock.calls[0][0]).toMatchObject({ capital: 5000, watchlist_crypto: ['SOL', 'PEPE'] })
})
