import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MethodsCard } from './MethodsCard'

test('shows what gets money, what is on trial and what was dropped, with the reason', async () => {
  render(<MethodsCard />)
  const table = screen.getByRole('table', { name: 'Methods tested' })
  expect(within(table).getAllByText('Gets money')).toHaveLength(2)
  expect(within(table).getAllByText('On trial')).toHaveLength(4)
  expect(within(table).queryByText(/No better than random stocks/)).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: /^Dropped/ }))
  expect(within(table).getByText(/No better than random stocks/)).toBeInTheDocument()
  expect(within(table).queryByText('Gets money')).toBeNull()
})
