import { render, screen, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'
import * as api from '../lib/api'
import { AppShell } from './AppShell'
import { ToastProvider } from './Toast'

test('mobile bottom navigation and running status', async () => {
  vi.spyOn(api, 'getHealth').mockResolvedValue({ ok: true, demo: false })
  vi.spyOn(api, 'getRuns').mockResolvedValue({ runs: [], running: { stocks: true, crypto: false }, sources: [] })
  render(<QueryClientProvider client={new QueryClient()}><ToastProvider><MemoryRouter><AppShell /></MemoryRouter></ToastProvider></QueryClientProvider>)
  expect(await screen.findByText('Running stocks…')).toBeInTheDocument()
  const mobile = screen.getByRole('navigation', { name: 'Primary mobile' })
  expect(within(mobile).getAllByRole('link')).toHaveLength(4)
  expect(within(mobile).getByRole('link', { name: /Stats/ })).toHaveAttribute('href', '/stats')
})
