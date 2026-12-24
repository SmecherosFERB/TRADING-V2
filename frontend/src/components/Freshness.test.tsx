import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query'
import { vi } from 'vitest'
import type { Run } from '../lib/types'
import { Freshness } from './Freshness'

const run = (id: number, finished_at: string | null) => ({ id, finished_at }) as Run

function Page({ load, form }: { load: () => Promise<string>; form: () => Promise<string> }) {
  const q = useQuery({ queryKey: ['signals'], queryFn: load })
  useQuery({ queryKey: ['settings'], queryFn: form })
  return <p>{q.data}</p>
}

function setup(load: () => Promise<string>, form = vi.fn().mockResolvedValue('typed')) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const ui = (runs?: Run[]) => <QueryClientProvider client={qc}><Freshness runs={runs} /><Page load={load} form={form} /></QueryClientProvider>
  const { rerender } = render(ui())
  return { show: (runs: Run[]) => rerender(ui(runs)), form }
}

test('an open page is read again when a run finishes, but not the forms', async () => {
  const load = vi.fn().mockResolvedValueOnce('yesterday').mockResolvedValue('today')
  const { show, form } = setup(load)
  show([run(8, 'x')])
  expect(await screen.findByText('yesterday')).toBeInTheDocument()
  show([run(9, null), run(8, 'x')])                                   // still running: nothing new to read
  expect(load).toHaveBeenCalledTimes(1)
  show([run(9, 'y'), run(8, 'x')])
  expect(await screen.findByText('today')).toBeInTheDocument()
  expect(form).toHaveBeenCalledTimes(1)
})

test('a banner says when something could not be loaded, and goes away once it is', async () => {
  const load = vi.fn().mockRejectedValueOnce(new Error('down')).mockResolvedValue('fine')
  setup(load)
  expect(await screen.findByRole('alert')).toHaveTextContent('could not be loaded')
  await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
  expect(await screen.findByText('fine')).toBeInTheDocument()
  await waitFor(() => expect(screen.queryByRole('alert')).not.toBeInTheDocument())
})
