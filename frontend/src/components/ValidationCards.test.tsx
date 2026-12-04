import { render, screen } from '@testing-library/react'
import { OutOfSampleCard, CalibrationCard, verdict } from './ValidationCards'
import type { Validation } from '../lib/types'

const agg = (n: number, wr: number, ex: number) => ({ n, win_rate: wr, win_ci: [wr - 0.05, wr + 0.05] as [number, number], expectancy: ex, expectancy_ci: null })
const v: Validation = {
  recent_years: 3,
  live_calibration: [],
  setups: {
    pullback: { periods: { cutoff: '2023-12-03', older: agg(6424, 0.437, 0.066), recent: agg(4008, 0.445, 0.124) },
      calibration: [{ bucket: '≥70', n: 139, predicted: 0.78, actual: 0.6, ci: [0.52, 0.68] }, { bucket: '40–50', n: 5000, predicted: 0.45, actual: 0.452, ci: [0.44, 0.46] }],
      n_trades: 10432, updated_at: '2026-12-03T10:00:00', live: agg(0, 0, 0) },
  },
}

test('out-of-sample table shows the three periods and the in-sample explanation', () => {
  render(<OutOfSampleCard data={v} />)
  expect(screen.getByText('Older years')).toBeInTheDocument()
  expect(screen.getByText('Last 3 years')).toBeInTheDocument()
  expect(screen.getByText('Live tracked')).toBeInTheDocument()
  expect(screen.getByText('6,424')).toBeInTheDocument()
  expect(screen.getByText(/true out-of-sample test/)).toBeInTheDocument()
})

test('calibration verdicts', () => {
  expect(verdict(0.78, 0.6)).toBe('overestimates by 18 points')
  expect(verdict(0.45, 0.452)).toBe('about right')
  expect(verdict(0.25, 0.46)).toBe('underestimates by 21 points')
  render(<CalibrationCard backtest={v.setups.pullback.calibration} live={[]} setupLabel="Trend pullback" />)
  expect(screen.getByText('overestimates by 18 points')).toBeInTheDocument()
})

test('empty validation message', () => {
  render(<OutOfSampleCard data={{ setups: {}, live_calibration: [], recent_years: 3 }} />)
  expect(screen.getByText(/computed at the next universe-stats refresh/)).toBeInTheDocument()
})

test('the live series says it covers all setups', () => {
  const live = [{ bucket: '40–50', n: 12, predicted: 0.45, actual: 0.5, ci: [0.3, 0.7] as [number, number] }]
  render(<CalibrationCard backtest={[]} live={live} setupLabel="Pullback" />)
  expect(screen.getByText('Live tracked signals (all setups)')).toBeInTheDocument()
})
