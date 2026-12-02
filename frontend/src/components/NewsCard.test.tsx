import { render, screen } from '@testing-library/react'
import { NewsCard } from './NewsCard'
import type { SignalContext } from '../lib/types'

const ctx: SignalContext = {
  earnings_date: '2026-12-09',
  earnings_in_days: 3,
  news: [{ title: 'Company prices $500M share offering', link: 'https://e/1', source: 'Yahoo Finance', published: '2026-12-03T10:00:00+00:00', tags: ['dilution'] }],
  sentiment: { bullish_pct: 0.9, tagged: 20, msgs_per_hour: 35, baseline: 10, crowded: true, label: 'crowded' },
  vetoed: true,
  unavailable: [],
}

test('shows earnings, crowded sentiment and veto tags', () => {
  render(<NewsCard context={ctx} market="stocks" />)
  expect(screen.getByText(/in 3 trading days/)).toBeInTheDocument()
  expect(screen.getByText('Crowded')).toBeInTheDocument()
  const chip = screen.getByText('dilution')
  expect(chip.className).toMatch(/rose/)
  expect(screen.getByRole('link', { name: /share offering/ })).toHaveAttribute('target', '_blank')
})

test('handles signals without recorded context', () => {
  render(<NewsCard context={null} market="stocks" />)
  expect(screen.getByText('No context recorded for this signal')).toBeInTheDocument()
})

test('notes unavailable sources', () => {
  render(<NewsCard context={{ ...ctx, sentiment: null, news: [], unavailable: ['news', 'stocktwits'] }} market="stocks" />)
  expect(screen.getByText(/News unavailable/)).toBeInTheDocument()
})
