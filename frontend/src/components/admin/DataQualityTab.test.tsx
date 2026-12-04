import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { vi } from 'vitest'
import * as api from '../../lib/api'
import { DataQualityTab } from './DataQualityTab'

const wrap = (ui: React.ReactNode) =>
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>{ui}</QueryClientProvider>)

test('lists issues with severity', async () => {
  vi.spyOn(api, 'getDataQuality').mockResolvedValue({ run_id: 9, issues: [
    { run_id: 9, symbol: 'BRK', check: 'high_low_consistency', severity: 'error', detail: 'high/low outside the open-close range on 2026-11-27', first_date: '2026-11-27' },
    { run_id: 9, symbol: 'MRNA', check: 'big_move', severity: 'warning', detail: 'daily move of 70%', first_date: '2026-11-03' },
  ] })
  wrap(<DataQualityTab />)
  expect(await screen.findByText('BRK')).toBeInTheDocument()
  expect(screen.getByText('Skipped')).toBeInTheDocument()
  expect(screen.getByText('Warning')).toBeInTheDocument()
  expect(screen.getByText(/1 symbol skipped/)).toBeInTheDocument()
})

test('says when there are no problems', async () => {
  vi.spyOn(api, 'getDataQuality').mockResolvedValue({ run_id: null, issues: [] })
  wrap(<DataQualityTab />)
  expect(await screen.findByText('No data problems')).toBeInTheDocument()
})

test('warnings and skips are both counted per symbol, with labels for every check', async () => {
  vi.spyOn(api, 'getDataQuality').mockResolvedValue({ run_id: 9, issues: [
    { run_id: 9, symbol: 'AAA', check: 'big_move', severity: 'warning', detail: 'x', first_date: null },
    { run_id: 9, symbol: 'AAA', check: 'stale', severity: 'warning', detail: 'y', first_date: null },
    { run_id: 9, symbol: 'BBB', check: 'invalid_data', severity: 'error', detail: 'z', first_date: null },
  ] })
  wrap(<DataQualityTab />)
  expect(await screen.findByText(/1 symbol skipped, 1 symbol with warnings/)).toBeInTheDocument()
  expect(screen.getByText('Missing / non-numeric data')).toBeInTheDocument()
})
