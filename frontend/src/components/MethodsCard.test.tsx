import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MethodsCard } from './MethodsCard'

test('shows what gets money, what is on trial and what was dropped, with the reason', async () => {
  render(<MethodsCard />)
  const table = screen.getByRole('table', { name: 'Methods tested' })
  expect(within(table).getByText(/No better than random stocks/)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: /Gets money/ }))
  expect(within(table).getAllByRole('row')).toHaveLength(3)
  expect(within(table).queryByText(/Turn of the month/)).toBeNull()
})
