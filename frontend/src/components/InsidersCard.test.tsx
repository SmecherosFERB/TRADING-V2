import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { vi } from 'vitest'
import * as api from '../lib/api'
import { InsidersCard } from './InsidersCard'

const wrap = (ui: React.ReactNode) =>
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>{ui}</QueryClientProvider>)

test('renders summary and latest transactions', async () => {
  vi.spyOn(api, 'getInsiders').mockResolvedValue({
    summary: { buys_3m: 0, sells_3m: 4, buys_12m: 17, sells_12m: 18, net_shares_3m: -125865, net_shares_12m: 448720 },
    trades: [{ insider: 'MCCLAIN SEAN', relation: 'Officer', date: '2026-10-29', type: 'Disposition (Non Open Market)', shares: 79860, price: 12.1 }],
  })
  wrap(<InsidersCard signalId={7} />)
  expect(await screen.findByText('MCCLAIN SEAN')).toBeInTheDocument()
  expect(screen.getByText('-125,865')).toBeInTheDocument()
  expect(screen.getByText('79,860')).toBeInTheDocument()
})

test('says unavailable when the source fails', async () => {
  vi.spyOn(api, 'getInsiders').mockRejectedValue(new api.ApiError(503, 'Insider data unavailable'))
  wrap(<InsidersCard signalId={7} />)
  expect(await screen.findByText(/Insider data unavailable/)).toBeInTheDocument()
})

test('greys trades that are not open-market', async () => {
  vi.spyOn(api, 'getInsiders').mockResolvedValue({
    summary: { buys_3m: 0, sells_3m: 0, buys_12m: 1, sells_12m: 0, net_shares_3m: 0, net_shares_12m: 0 },
    trades: [{ insider: 'SZELA MARY T', relation: 'Director', date: '2026-06-30', type: 'Buy', shares: 12900, price: 11.54, open_market: true },
      { insider: 'SIROSH JOSEPH', relation: 'Director', date: '2026-06-04', type: 'Acquisition (Non Open Market)', shares: 10100, price: null, open_market: false }],
  })
  wrap(<InsidersCard signalId={7} />)
  expect(await screen.findByText('SIROSH JOSEPH')).toBeInTheDocument()
  expect(screen.getAllByText(/not an open-market trade/)).toHaveLength(1)
})

test('labels planned (10b5-1) trades', async () => {
  vi.spyOn(api, 'getInsiders').mockResolvedValue({
    summary: { buys_3m: 0, sells_3m: 1, buys_12m: 0, sells_12m: 1, net_shares_3m: -5, net_shares_12m: -5 },
    trades: [{ insider: 'PLAN SELLER', relation: 'Officer', date: '2026-06-30', type: 'Automatic Sell', shares: 5, price: 10, open_market: true, planned: true }],
  } as never)
  wrap(<InsidersCard signalId={7} />)
  expect(await screen.findByText(/planned 10b5-1 trade/)).toBeInTheDocument()
})
