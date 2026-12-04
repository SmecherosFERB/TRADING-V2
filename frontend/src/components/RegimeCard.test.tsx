import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { RegimeCard } from './RegimeCard'
import type { Regime } from '../lib/types'

const regime = { market: 'stocks', as_of: '2026-12-01', score: 43, zone: 'Cautious', exposure_ceiling: 29, entries: 'reduced',
  confidence: 'high', components: { breadth: { score: 51, weight: 20, detail: 'Breadth 8MA 0.59' } } } as unknown as Regime

test('the whole header toggles details with visible text', async () => {
  render(<RegimeCard market="stocks" regime={regime} />)
  const header = screen.getByRole('button', { name: /Cautious/ })
  expect(header).toHaveTextContent('Details')
  await userEvent.click(header)
  expect(screen.getByText('Breadth 8MA 0.59')).toBeInTheDocument()
  expect(header).toHaveTextContent('Hide')
})

test('the header button holds only inline content (valid HTML) and has a short name', () => {
  render(<RegimeCard market="stocks" regime={regime} />)
  const header = screen.getByRole('button', { name: /Cautious/ })
  expect(header.querySelector('div')).toBeNull()
  expect(header).toHaveAccessibleName(/regime: Cautious, score 43/)
})
