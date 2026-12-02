import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { vi } from 'vitest'
import * as api from '../lib/api'
import { EventsCard } from './EventsCard'
import { ToastProvider } from './Toast'

const ev = { id: 3, market: 'stocks' as const, symbol: 'ABSI', day: '2099-12-08', kind: 'clinical' as const, note: 'ASH readout', block: true }

const wrap = (ui: React.ReactNode) =>
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><ToastProvider>{ui}</ToastProvider></QueryClientProvider>)

test('lists upcoming events for the symbol and deletes one', async () => {
  const get = vi.spyOn(api, 'getEvents').mockResolvedValue([ev])
  const del = vi.spyOn(api, 'deleteEvent').mockResolvedValue({ deleted: 3 })
  wrap(<EventsCard symbol="ABSI" market="stocks" />)
  expect(await screen.findByText('ASH readout')).toBeInTheDocument()
  expect(screen.getByText('Blocks')).toBeInTheDocument()
  expect(get).toHaveBeenCalledWith({ symbol: 'ABSI', market: 'stocks', upcoming: true })
  await userEvent.click(screen.getByRole('button', { name: /Delete ASH readout/ }))
  await waitFor(() => expect(del).toHaveBeenCalledWith(3))
})

test('adds an event for the symbol', async () => {
  vi.spyOn(api, 'getEvents').mockResolvedValue([])
  const add = vi.spyOn(api, 'addEvent').mockResolvedValue(ev)
  wrap(<EventsCard symbol="ABSI" market="stocks" />)
  await userEvent.type(await screen.findByLabelText('Date'), '2099-12-08')
  await userEvent.selectOptions(screen.getByLabelText('Kind'), 'clinical')
  await userEvent.type(screen.getByLabelText('Note'), 'ASH readout')
  await userEvent.click(screen.getByRole('button', { name: 'Add event' }))
  await waitFor(() => expect(add).toHaveBeenCalledWith({ market: 'stocks', symbol: 'ABSI', day: '2099-12-08', kind: 'clinical', note: 'ASH readout', block: true }))
})

test('without a symbol the form asks for symbol and market', async () => {
  vi.spyOn(api, 'getEvents').mockResolvedValue([])
  const add = vi.spyOn(api, 'addEvent').mockResolvedValue(ev)
  wrap(<EventsCard />)
  await userEvent.type(await screen.findByLabelText('Symbol'), 'sol')
  await userEvent.selectOptions(screen.getByLabelText('Market'), 'crypto')
  await userEvent.type(screen.getByLabelText('Date'), '2099-12-20')
  await userEvent.type(screen.getByLabelText('Note'), 'Token unlock')
  await userEvent.click(screen.getByLabelText('Block signals'))
  await userEvent.click(screen.getByRole('button', { name: 'Add event' }))
  await waitFor(() => expect(add).toHaveBeenCalledWith({ market: 'crypto', symbol: 'SOL', day: '2099-12-20', kind: 'other', note: 'Token unlock', block: false }))
})

test('rejects a date in the past', async () => {
  vi.spyOn(api, 'getEvents').mockResolvedValue([])
  const add = vi.spyOn(api, 'addEvent').mockResolvedValue(ev)
  wrap(<EventsCard symbol="ABSI" market="stocks" />)
  await userEvent.type(await screen.findByLabelText('Date'), '2020-01-01')
  await userEvent.type(screen.getByLabelText('Note'), 'old')
  await userEvent.click(screen.getByRole('button', { name: 'Add event' }))
  expect(await screen.findByRole('alert')).toHaveTextContent(/past/)
  expect(add).not.toHaveBeenCalled()
})

test('tells you when a delete fails', async () => {
  vi.spyOn(api, 'getEvents').mockResolvedValue([ev])
  vi.spyOn(api, 'deleteEvent').mockRejectedValue(new api.ApiError(500, 'boom'))
  wrap(<EventsCard symbol="ABSI" market="stocks" />)
  await userEvent.click(await screen.findByRole('button', { name: /Delete ASH readout/ }))
  expect(await screen.findByText(/Could not delete the event/)).toBeInTheDocument()
})
