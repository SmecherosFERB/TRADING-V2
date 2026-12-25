import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, vi } from 'vitest'
import * as api from '../lib/api'
import type { Look as LookData, NewsCheck } from '../lib/types'
import { ToastProvider } from '../components/Toast'
import Look from './Look'

vi.mock('../components/PriceChart', () => ({ PriceChart: ({ bars }: { bars: unknown[] }) => <div data-testid="chart">{bars.length}</div> }))

const look: LookData = {
  symbol: 'NVDA', market: 'stocks', currency: 'USD', grown_in: 'USD', name: 'NVIDIA Corporation', live: null, price: 141.83, on: '2026-12-24', change: 0.0072, since: '2016-12-21', days: 2516,
  returns: { '1': -0.0857, '3': -0.3675, '6': 0.02, '12': null }, average_200: 197.56, high_52w: 238.9, low_52w: 119.2, day: { usual: 0.0329, worst: -0.1401 },
  worst_fall: { depth: -0.6634, from: '2021-11-29', to: '2022-10-14', now: -0.4062 },
  spy: { wild: 3.47, together: 0.72, grown: { '1': { own: 755, spy: 1084 }, '5': { own: 4813, spy: 1681 } }, worst_fall: -0.3372 },
  bars: Array.from({ length: 520 }, () => ({ time: '2026-01-01', open: 1, high: 1, low: 1, close: 1, volume: 1 })),
  app: { holds: [], position: false, signal: null, scanned: true, watched: false, can_watch: true, can_hold: [] },
}
const news: NewsCheck = {
  symbol: 'NVDA', market: 'stocks', hours: 24, name: 'NVIDIA Corporation', fetched_at: '2026-12-04T08:30:00+00:00', cached: false,
  items: [
    { platform: 'news', source: 'Reuters', title: 'Nvidia wins export approval', text: '', url: 'https://e/1', published: '2026-12-04T08:00:00+00:00', author: null, tags: ['m&a'], also_in: ['Yahoo Finance'] },
    { platform: 'reddit', source: 'r/wallstreetbets', title: 'NVDA calls?', text: 'Thinking about $NVDA calls', url: 'https://e/3', published: '2026-12-04T06:00:00+00:00', author: 'u1', tags: [], also_in: [] },
  ],
  sources: [{ name: 'Finviz', platform: 'news', status: 'ok', count: 1, error: null }, { name: 'Reddit', platform: 'reddit', status: 'unavailable', count: 0, error: '403 Blocked' }],
}

beforeEach(() => localStorage.clear())
afterEach(() => vi.restoreAllMocks())

function show(path = '/look?symbol=NVDA&market=stocks', d: Partial<LookData> = {}) {
  const getLook = vi.spyOn(api, 'getLook').mockResolvedValue({ ...look, ...d })
  const getNews = vi.spyOn(api, 'getNewsCheck').mockResolvedValue(news)
  vi.spyOn(api, 'getPortfolioTrades').mockResolvedValue({ holdings: [] } as never)
  render(<QueryClientProvider client={new QueryClient()}><ToastProvider><MemoryRouter initialEntries={[path]}><Look /></MemoryRouter></ToastProvider></QueryClientProvider>)
  return { getLook, getNews }
}

test('says in plain words how it trends, what it risks and what SPY did', async () => {
  show()
  expect(await screen.findByRole('heading', { name: /NVIDIA Corporation/ })).toBeInTheDocument()
  expect(screen.getByText(/1 of 3 trends up/)).toBeInTheDocument()
  expect(screen.getByText(/Now 28% below its average/)).toBeInTheDocument()
  expect(screen.getByText(/Four days in five/)).toHaveTextContent('less than $33. Its worst day of the last year cost $140.')
  expect(screen.getByText(/It swings/)).toHaveTextContent('3.5 times as much as SPY: $290 in it moves your account like $1,000 in SPY. It mostly rises and falls together with it.')
  expect(screen.getByRole('row', { name: /5 years ago/ })).toHaveTextContent('$4,813$1,681')
  expect(screen.getByTestId('chart')).toHaveTextContent('252')
})

test('a coin the portfolios can hold is not called a small coin', async () => {
  show('/look?symbol=BTC&market=crypto', { symbol: 'BTC', market: 'crypto', app: { ...look.app, can_hold: ['Core book', 'Fast crypto trend'] } })
  expect(await screen.findByText(/can hold it/)).toHaveTextContent('The Core book and the Fast crypto trend can hold it')
  expect(screen.queryByText(/no small coins/)).not.toBeInTheDocument()
})

test('watching adds the symbol to the list that is there now', async () => {
  show()
  vi.spyOn(api, 'getSettings').mockResolvedValue({ capital: 1, risk_pct: 1, watchlist_stocks: ['AMD'], watchlist_crypto: [] })
  const put = vi.spyOn(api, 'putSettings').mockResolvedValue({} as never)
  await userEvent.click(await screen.findByRole('button', { name: 'Watch' }))
  await waitFor(() => expect(put).toHaveBeenCalledWith({ watchlist_stocks: ['AMD', 'NVDA'] }))
})

test('typing a name shows suggestions; arrow and Enter open one', async () => {
  const { getLook } = show('/look')
  vi.spyOn(api, 'findSymbols').mockResolvedValue([{ symbol: 'AAPL', market: 'stocks', name: 'Apple Inc.', kind: 'Stock', where: 'NASDAQ' }, { symbol: 'SOL', market: 'crypto', name: 'Solana', kind: 'Coin', where: null }])
  await userEvent.type(screen.getByRole('combobox'), 'so')
  expect(await screen.findByRole('option', { name: /Solana/ })).toBeInTheDocument()
  await userEvent.keyboard('{ArrowDown}{ArrowDown}{Enter}')
  await waitFor(() => expect(getLook).toHaveBeenCalledWith('crypto', 'SOL'))
})

test('a symbol typed in full opens even when the search is down', async () => {
  const { getLook } = show('/look')
  vi.spyOn(api, 'findSymbols').mockRejectedValue(new Error('down'))
  await userEvent.type(screen.getByRole('combobox'), 'absi{Enter}')
  await waitFor(() => expect(getLook).toHaveBeenCalledWith('stocks', 'ABSI'))
})

test('an unknown symbol says so and what was looked up is remembered', async () => {
  const { getLook } = show()
  await screen.findByRole('heading', { name: /NVIDIA Corporation/ })
  expect(JSON.parse(localStorage.getItem('tv2-looked-up')!)).toEqual([{ symbol: 'NVDA', market: 'stocks' }])
  getLook.mockRejectedValue(new Error('No prices found for ZZZ. Check the symbol'))
  vi.spyOn(api, 'findSymbols').mockResolvedValue([])
  await userEvent.clear(screen.getByRole('combobox'))
  await userEvent.type(screen.getByRole('combobox'), 'zzz{Enter}')
  expect(await screen.findByText('Nothing found for ZZZ')).toBeInTheDocument()
  expect(JSON.parse(localStorage.getItem('tv2-looked-up')!)).toHaveLength(1)
})

test('news: the window refetches, platforms filter, a source that is down is named', async () => {
  const { getNews } = show('/look?symbol=NVDA&hours=72')
  expect(await screen.findByRole('link', { name: 'Nvidia wins export approval' })).toHaveAttribute('href', 'https://e/1')
  expect(getNews).toHaveBeenCalledWith('stocks', 'NVDA', 72)
  expect(screen.getByText(/Reddit: unavailable/)).toBeInTheDocument()
  await userEvent.click(within(screen.getByRole('group', { name: 'Filter by platform' })).getByRole('button', { name: /Reddit/ }))
  expect(screen.queryByRole('link', { name: 'Nvidia wins export approval' })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: '1 week' }))
  await waitFor(() => expect(getNews).toHaveBeenLastCalledWith('stocks', 'NVDA', 168))
  expect(await screen.findByRole('link', { name: 'Nvidia wins export approval' })).toBeInTheDocument()
})
