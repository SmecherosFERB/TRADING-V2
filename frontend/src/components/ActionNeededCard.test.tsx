import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { ActionNeededCard } from './ActionNeededCard'
import type { Position } from '../lib/types'

const pos = (symbol: string, alerts: Position['alerts']) => ({ id: 1, symbol, market: 'stocks', alerts } as unknown as Position)

test('sell alerts first; nothing when there are no alerts', () => {
  const { container, rerender } = render(<MemoryRouter><ActionNeededCard positions={[
    pos('AAA', [{ id: 1, kind: 'earnings', key: 'k', level: 'review', text: 'Consider selling — earnings', created_at: '', dismissed: false }]),
    pos('BBB', [{ id: 2, kind: 'stop_hit', key: 'k', level: 'sell', text: 'SELL — stop hit', created_at: '', dismissed: false }]),
  ]} /></MemoryRouter>)
  const items = screen.getAllByRole('listitem')
  expect(items[0]).toHaveTextContent('BBB')
  expect(items[0]).toHaveTextContent('SELL — stop hit')
  rerender(<MemoryRouter><ActionNeededCard positions={[pos('AAA', [])]} /></MemoryRouter>)
  expect(container).toBeEmptyDOMElement()
})
