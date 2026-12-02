import { render, screen } from '@testing-library/react'
import { WarningsCard } from './WarningsCard'

test('lists warnings and renders nothing when empty', () => {
  const { container, rerender } = render(<WarningsCard warnings={[]} />)
  expect(container).toBeEmptyDOMElement()
  rerender(<WarningsCard warnings={[{ code: 'wide_stop', text: 'Wide stop: 14.2% below entry' }]} />)
  expect(screen.getByText(/Wide stop: 14.2%/)).toBeInTheDocument()
})
