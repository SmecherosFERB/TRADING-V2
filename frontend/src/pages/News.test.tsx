import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'
import * as api from '../lib/api'
import News from './News'
import type { NewsCheck } from '../lib/types'

const data: NewsCheck = {
  symbol: 'NVDA', market: 'stocks', hours: 24, name: 'NVIDIA Corporation', fetched_at: '2026-12-04T08:30:00+00:00', cached: false,
  items: [
    { platform: 'news', source: 'Reuters', title: 'Nvidia wins export approval', text: '', url: 'https://e/1', published: '2026-12-04T08:00:00+00:00', author: null, tags: ['m&a'], also_in: ['Yahoo Finance'] },
    { platform: 'stocktwits', source: 'StockTwits', title: '$NVDA breaking out', text: '$NVDA breaking out, volume is huge today', url: 'https://e/2', published: '2026-12-04T07:00:00+00:00', author: 'bull1', tags: [], also_in: [] },
    { platform: 'reddit', source: 'r/wallstreetbets', title: 'NVDA calls?', text: 'Thinking about $NVDA calls', url: 'https://e/3', published: '2026-12-04T06:00:00+00:00', author: 'u1', tags: [], also_in: [] },
  ],
  sources: [{ name: 'Finviz', platform: 'news', status: 'ok', count: 1, error: null },
    { name: 'Reddit', platform: 'reddit', status: 'unavailable', count: 0, error: '403 Blocked' }],
}

function setup(path = '/news?symbol=NVDA&market=stocks') {
  const get = vi.spyOn(api, 'getNewsCheck').mockResolvedValue(data)
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter initialEntries={[path]}><News /></MemoryRouter></QueryClientProvider>)
  return get
}

test('loads from the URL, shows items with platform, text and unavailable sources', async () => {
  const get = setup()
  expect(await screen.findByRole('link', { name: 'Nvidia wins export approval' })).toHaveAttribute('href', 'https://e/1')
  expect(get).toHaveBeenCalledWith('stocks', 'NVDA', 24)
  expect(screen.getByText('Thinking about $NVDA calls')).toBeInTheDocument()
  expect(screen.getByText(/also in Yahoo Finance/)).toBeInTheDocument()
  expect(screen.getByText(/Reddit: unavailable/)).toBeInTheDocument()
})

test('window buttons refetch and platform chips filter', async () => {
  const get = setup()
  await screen.findByRole('link', { name: 'Nvidia wins export approval' })
  await userEvent.click(screen.getByRole('button', { name: '1 week' }))
  await waitFor(() => expect(get).toHaveBeenLastCalledWith('stocks', 'NVDA', 168))
  await userEvent.click(within(screen.getByRole('group', { name: 'Filter by platform' })).getByRole('button', { name: /Reddit/ }))
  expect(screen.queryByRole('link', { name: 'Nvidia wins export approval' })).not.toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'NVDA calls?' })).toBeInTheDocument()
})

test('typing a symbol and pressing Check news', async () => {
  const get = setup('/news')
  await userEvent.type(screen.getByLabelText('Symbol'), 'absi')
  await userEvent.click(screen.getByRole('button', { name: 'Check news' }))
  await waitFor(() => expect(get).toHaveBeenCalledWith('stocks', 'ABSI', 24))
})

test('a bad hours value in the link falls back to 24h, and the cached label shows its age', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true, now: new Date('2026-12-04T08:35:00Z') })
  const get = vi.spyOn(api, 'getNewsCheck').mockResolvedValue({ ...data, cached: true })
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter initialEntries={['/news?symbol=NVDA&market=bogus&hours=abc']}><News /></MemoryRouter></QueryClientProvider>)
  await screen.findByRole('link', { name: 'Nvidia wins export approval' })
  expect(get).toHaveBeenCalledWith('stocks', 'NVDA', 24)
  expect(screen.getByText(/cached 5 min ago/)).toBeInTheDocument()
  vi.useRealTimers()
})

test('changing the window resets the platform filter', async () => {
  setup()
  await screen.findByRole('link', { name: 'Nvidia wins export approval' })
  await userEvent.click(within(screen.getByRole('group', { name: 'Filter by platform' })).getByRole('button', { name: /Reddit/ }))
  await userEvent.click(screen.getByRole('button', { name: '72h' }))
  expect(await screen.findByRole('link', { name: 'Nvidia wins export approval' })).toBeInTheDocument()
})
