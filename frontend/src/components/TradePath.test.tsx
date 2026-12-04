import { render, screen, waitFor } from '@testing-library/react'
import { TradePath } from './TradePath'

test('shows where the price sits between stop and target, described for screen readers', async () => {
  render(<TradePath entry={10} stop={8} target={14} last={12} r={1} />)
  const path = screen.getByRole('img', { name: 'Price 12.00: +1.0R — between stop 8.00 and target 14.00' })
  await waitFor(() => expect(path.querySelector('[data-marker]')).toHaveStyle({ left: '66.6667%' }))
})

test('shorts run the other way and a missing target falls back to 2R', () => {
  render(<TradePath entry={100} stop={105} target={null} last={95} r={1} short />)
  expect(screen.getByRole('img', { name: /target 90.00/ })).toBeInTheDocument()
})
