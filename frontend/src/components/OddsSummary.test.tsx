import { bestOdds } from './OddsSummary'
import type { Signal } from '../lib/types'

test('shows the odds the score used when stored', () => {
  const s = { odds_symbol: { n: 12, win_rate: 0.78, low_sample: false }, odds_setup: { n: 1626, win_rate: 0.42 },
    odds_used: { n: 1626, win_rate: 0.47, expectancy: 0.2, low_sample: false } } as unknown as Signal
  const b = bestOdds(s)
  expect(b.odds.win_rate).toBe(0.47)
  expect(b.scope).toBe('used')
})
