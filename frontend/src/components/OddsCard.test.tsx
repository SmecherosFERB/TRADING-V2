import { render, screen } from '@testing-library/react'
import { OddsCard } from './OddsCard'
import type { Odds } from '../lib/types'

const odds = (o: Partial<Odds>): Odds => ({
  n: 23, win_rate: 0.61, avg_r: 1.9, expectancy: 0.62, low_sample: false, not_triggered: 2,
  cases: [{ signal_date: '2025-03-04', state: 'target', r: 1.98 }], mc_target_first: 0.55, ...o,
})

test('shows win rate and Monte Carlo odds', () => {
  render(<OddsCard symbol={odds({})} setup={null} />)
  expect(screen.getByText('61%')).toBeInTheDocument()
  expect(screen.getByText('55%')).toBeInTheDocument()
})

test('flags low sample', () => {
  render(<OddsCard symbol={odds({ n: 4, low_sample: true })} setup={null} />)
  expect(screen.getByText('Small sample')).toBeInTheDocument()
})

test('warns that universe history has survivorship bias', () => {
  render(<OddsCard symbol={odds({})} setup={odds({ n: 155 })} />)
  expect(screen.getByText(/survivors/i)).toBeInTheDocument()
})

test('names the universe bucket', () => {
  render(<OddsCard symbol={odds({})} setup={{ ...odds({ n: 400 }), bucket: 'all' } as Odds} />)
  expect(screen.getByText(/all market states/)).toBeInTheDocument()
})

test('shows the 95% range when provided', () => {
  render(<OddsCard symbol={odds({})} setup={null} ranges={{ symbol: [0.45, 0.94], setup: null }} />)
  expect(screen.getByText(/95% range 45–94%/)).toBeInTheDocument()
})
