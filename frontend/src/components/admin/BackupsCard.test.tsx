import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { ToastProvider } from '../Toast'
import { BackupsCard } from './BackupsCard'

const show = () => render(<QueryClientProvider client={new QueryClient()}><ToastProvider><BackupsCard /></ToastProvider></QueryClientProvider>)
const reply = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals() })

it('lists the backups with a download link each', async () => {
  const at = new Date().toISOString()
  vi.stubGlobal('fetch', vi.fn(async () => reply({ backups: [{ name: 'backup-x-daily.zip', at, kind: 'daily', bytes: 2_500_000 }] })))
  show()
  expect(await screen.findByRole('link', { name: /Download the backup/ })).toHaveAttribute('href', '/api/admin/backups/backup-x-daily.zip')
  expect(screen.getByText('Daily, 2.4 MB')).toBeInTheDocument()
  expect(screen.queryByText(/two days old/)).toBeNull()
})

it('warns when the newest one is old', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => reply({ backups: [{ name: 'a.zip', at: '2026-01-01T00:00:00+00:00', kind: 'daily', bytes: 10 }] })))
  show()
  expect(await screen.findByText(/more than two days old/)).toBeInTheDocument()
})

it('restores a file only after a yes, and says when it was refused', async () => {
  const calls: RequestInit[] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    if (!String(url).endsWith('/restore')) return reply({ backups: [] })
    calls.push(init!)
    return reply({ detail: 'This is not a backup of TRADING-V2' }, 422)
  }))
  const ask = vi.spyOn(window, 'confirm').mockReturnValue(false)
  show()
  const input = await screen.findByLabelText('Backup file to restore')
  const f = new File(['x'], 'old.zip')
  fireEvent.change(input, { target: { files: [f] } })
  expect(calls).toHaveLength(0)
  ask.mockReturnValue(true)
  fireEvent.change(input, { target: { files: [f] } })
  expect(await screen.findByText(/Nothing was changed: This is not a backup/)).toBeInTheDocument()
  await waitFor(() => expect(new Headers(calls[0].headers).get('content-type')).toBe('application/zip'))
})
