import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { vi } from 'vitest'
import * as api from '../lib/api'
import { ToastProvider } from './Toast'
import { RiskProfile } from './RiskProfile'

const field = (key: string, value: number) => ({ key, group: 'Risk', label: key, help: '', type: 'float', min: null, max: null, unit: '', value, default: value, overridden: false })
const STRATS = ['pullback', 'high52', 'momentum_burst']

function setup(risk = 0.25, open = 2.5, maxPos = 8, odd?: string) {
  vi.spyOn(api, 'getAdminSettings').mockResolvedValue(STRATS.flatMap((s) => [
    field(`strategies.${s}.risk.per_trade_pct`, s === odd ? 0.8 : risk), field(`strategies.${s}.risk.max_open_risk_pct`, open),
    field(`strategies.${s}.risk.max_positions`, maxPos)]) as never)
  const putA = vi.spyOn(api, 'putAdminSettings').mockResolvedValue([] as never)
  render(<QueryClientProvider client={new QueryClient()}><ToastProvider><RiskProfile /></ToastProvider></QueryClientProvider>)
  return { putA }
}

test('shows the matching profile and sets every signal strategy in one click', async () => {
  const { putA } = setup()
  expect(await screen.findByRole('radio', { name: /Normal/ })).toBeChecked()
  await userEvent.click(screen.getByRole('radio', { name: /Careful/ }))
  await waitFor(() => expect(putA).toHaveBeenCalled())
  const patch = putA.mock.calls[0][0] as Record<string, number>
  for (const s of STRATS) {
    expect(patch[`strategies.${s}.risk.per_trade_pct`]).toBe(0.15)
    expect(patch[`strategies.${s}.risk.max_open_risk_pct`]).toBe(1.5)
    expect(patch[`strategies.${s}.risk.max_positions`]).toBe(6)
  }
})

test('strategies with their own different numbers show as custom', async () => {
  setup(0.25, 2.5, 8, 'high52')
  expect(await screen.findByText(/Custom: your signal strategies have their own risk numbers/)).toBeInTheDocument()
  expect(screen.getByRole('radio', { name: /Normal/ })).not.toBeChecked()
})

test('every profile shows its backtest, the worst drop included, with SPY for comparison', async () => {
  setup()
  expect(await screen.findByRole('radio', { name: /Bold.*\+17\.5% a year.*worst drop −22\.4%/ })).toBeInTheDocument()
  expect(screen.getByRole('radio', { name: /Careful.*\+17\.0% a year.*worst drop −19\.3%/ })).toBeInTheDocument()
  expect(screen.getByText(/not a promise. SPY over the same time: \+13\.8% a year/)).toBeInTheDocument()
})
