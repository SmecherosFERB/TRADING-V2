import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { vi } from 'vitest'
import * as api from '../lib/api'
import { JournalCard } from './JournalCard'

const show = () => render(<QueryClientProvider client={new QueryClient()}><JournalCard /></QueryClientProvider>)

test('an intact journal says so, with its size, last fingerprint and a CSV download', async () => {
  vi.spyOn(api, 'getJournalCheck').mockResolvedValue({ ok: true, n: 1234, first: '2026-12-23T10:00:00+00:00', broken_at: null, last: null, last_hash: 'ab12cd34ef56' + '0'.repeat(52) })
  show()
  expect(await screen.findByText('Signal journal — intact')).toBeInTheDocument()
  expect(screen.getByText(/1,234 entries since/)).toBeInTheDocument()
  expect(screen.getByText(/Last fingerprint ab12cd34ef56…/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: /Download CSV/ })).toHaveAttribute('href', '/api/journal.csv')
})

test('a broken chain is shown loudly with the entry where it broke', async () => {
  vi.spyOn(api, 'getJournalCheck').mockResolvedValue({ ok: false, n: 10, first: '2026-12-23T10:00:00+00:00', broken_at: 7, last: null, last_hash: null })
  show()
  expect(await screen.findByText('Signal journal — BROKEN')).toBeInTheDocument()
  expect(screen.getByText(/Entry #7 was changed after it was written/)).toBeInTheDocument()
})
