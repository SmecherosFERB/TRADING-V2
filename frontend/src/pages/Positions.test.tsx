import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'
import * as api from '../lib/api'
import Positions from './Positions'
import { ToastProvider } from '../components/Toast'
import type { PositionsResp } from '../lib/types'

const data: PositionsResp = {
  open: [{ id: 3, signal_id: 7, market: 'stocks', symbol: 'ABSI', setup: 'pullback', sector: 'Health Technology', opened_at: '2026-12-02',
    entry: 10.4, qty: 30, initial_stop: 8.85, stop: 8.85, target: 13.23, status: 'open', closed_at: null, exit_price: null, note: '',
    alerts: [{ id: 11, kind: 'offering', key: 'k', level: 'sell', text: 'SELL — share offering filed Dec 4 (424B5)', created_at: '', dismissed: false }],
    r_now: 0.4, pnl_now: 18.6, days_held: 1, last: 11.02, last_date: '2026-12-03' }],
  closed: [], summary: { n: 0, win_rate: null, avg_r: null, total_pnl: 0 },
  risk: { open_risk: 420, open_risk_pct: 4.2, max_pct: 6, positions: 1, max_positions: 8 },
}

function setup() {
  vi.spyOn(api, 'getPositions').mockResolvedValue(data)
  render(<QueryClientProvider client={new QueryClient()}><ToastProvider><MemoryRouter><Positions /></MemoryRouter></ToastProvider></QueryClientProvider>)
}

test('risk meter, alert dismiss and close', async () => {
  setup()
  expect(await screen.findByText(/4\.2% of 6%/)).toBeInTheDocument()
  expect(screen.getByText('SELL — share offering filed Dec 4 (424B5)')).toBeInTheDocument()
  const dismiss = vi.spyOn(api, 'dismissAlert').mockResolvedValue({ dismissed: 11 })
  await userEvent.click(screen.getByRole('button', { name: /Keep position/ }))
  await waitFor(() => expect(dismiss).toHaveBeenCalledWith(3, 11))
  const close = vi.spyOn(api, 'closePosition').mockResolvedValue({} as never)
  await userEvent.click(screen.getByRole('button', { name: /close ABSI/ }))
  await userEvent.type(screen.getByLabelText('Exit price'), '11.5')
  await userEvent.click(screen.getByRole('button', { name: 'Confirm close' }))
  await waitFor(() => expect(close).toHaveBeenCalledWith(3, 11.5, expect.stringMatching(/^\d{4}-\d{2}-\d{2}$/)))
})

test('delete a mistaken position after confirming', async () => {
  setup()
  const del = vi.spyOn(api, 'deletePosition').mockResolvedValue({ deleted: 3 })
  vi.spyOn(window, 'confirm').mockReturnValue(true)
  await userEvent.click(await screen.findByRole('button', { name: /Delete ABSI \(recorded by mistake\)/ }))
  await waitFor(() => expect(del).toHaveBeenCalledWith(3))
})
