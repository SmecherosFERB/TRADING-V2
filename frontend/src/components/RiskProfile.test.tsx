import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { vi } from 'vitest'
import * as api from '../lib/api'
import { ToastProvider } from './Toast'
import { RiskProfile } from './RiskProfile'

const field = (key: string, value: number) => ({ key, group: 'Risk', label: key, help: '', type: 'float', min: null, max: null, unit: '', value, default: value, overridden: false })

function setup(risk = 1, open = 6, maxPos = 8) {
  vi.spyOn(api, 'getSettings').mockResolvedValue({ capital: 10000, risk_pct: risk, watchlist_stocks: [], watchlist_crypto: [] })
  vi.spyOn(api, 'getAdminSettings').mockResolvedValue([field('risk.max_open_risk_pct', open), field('risk.max_positions', maxPos)] as never)
  const putS = vi.spyOn(api, 'putSettings').mockResolvedValue({} as never)
  const putA = vi.spyOn(api, 'putAdminSettings').mockResolvedValue([] as never)
  render(<QueryClientProvider client={new QueryClient()}><ToastProvider><RiskProfile /></ToastProvider></QueryClientProvider>)
  return { putS, putA }
}

test('shows the matching profile and applies another one in one click', async () => {
  const { putS, putA } = setup()
  const normal = await screen.findByRole('radio', { name: /Normal/ })
  expect(normal).toBeChecked()
  await userEvent.click(screen.getByRole('radio', { name: /Careful/ }))
  await waitFor(() => expect(putS).toHaveBeenCalledWith({ risk_pct: 0.5 }))
  expect(putA).toHaveBeenCalledWith({ 'risk.max_open_risk_pct': 4, 'risk.max_positions': 6 })
})

test('values that match no profile show as custom', async () => {
  setup(0.8, 6, 8)
  expect(await screen.findByText(/Custom: 0.8% per trade/)).toBeInTheDocument()
  expect(screen.getByRole('radio', { name: /Normal/ })).not.toBeChecked()
})
