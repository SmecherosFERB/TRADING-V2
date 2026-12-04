import { render, screen } from '@testing-library/react'
import { ScoreCard } from './SignalCards'
import type { Signal } from '../lib/types'

test('shows each part out of the weights the API sends and hides parts worth 0 points', () => {
  const s = {
    score: 80, market: 'crypto',
    breakdown: { setup: 0, relative_strength: 0, history: 0, liquidity: 0, regime: 80, sentiment: 0 },
    score_max: { setup: 0, relative_strength: 0, history: 0, liquidity: 0, regime: 100, sentiment: 10 },
  } as unknown as Signal
  render(<ScoreCard s={s} />)
  expect(screen.getByText('80.0 / 100')).toBeInTheDocument()
  expect(screen.queryByText('Setup quality')).not.toBeInTheDocument()
})

test('falls back to the default weights when the API sends none', () => {
  const s = { score: 50, breakdown: { setup: 15, regime: 10 } } as unknown as Signal
  render(<ScoreCard s={s} />)
  expect(screen.getByText('15.0 / 30')).toBeInTheDocument()
  expect(screen.getByText('10.0 / 15')).toBeInTheDocument()
})

test('a part worth 0 points now but scored earlier shows a dash, not "/ 0"', () => {
  const s = { score: 60, breakdown: { setup: 22.5 }, score_max: { setup: 0 } } as unknown as Signal
  render(<ScoreCard s={s} />)
  expect(screen.getByText('22.5 / —')).toBeInTheDocument()
})
