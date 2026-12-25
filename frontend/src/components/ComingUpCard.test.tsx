import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { afterEach, vi } from 'vitest'
import * as api from '../lib/api'
import { ComingUpCard } from './ComingUpCard'
import { TodayPlan } from './TodayPlan'

afterEach(() => vi.restoreAllMocks())

test('lists the next two weeks, the date once per day', async () => {
  vi.spyOn(api, 'getComing').mockResolvedValue([
    { on: '2026-12-31', kind: 'check', title: 'Core book check', detail: 'Runs after the close in New York.' },
    { on: '2026-12-31', kind: 'short', title: 'London: a short day', detail: 'Trading ends some hours earlier.' }])
  render(<QueryClientProvider client={new QueryClient()}><ComingUpCard /></QueryClientProvider>)
  expect(await screen.findByText('Core book check')).toBeInTheDocument()
  expect(screen.getAllByText('Thu 31')).toHaveLength(1)
})

test('the plan says when added money goes to work, and what a withdrawal does', () => {
  const plan = (moneyWaiting: number) => <MemoryRouter><TodayPlan positions={[]} signals={[]} regime={undefined} moneyWaiting={moneyWaiting} /></MemoryRouter>
  const { rerender } = render(plan(5000))
  expect(screen.getByText(/Nothing to do today/)).toHaveTextContent('The $5,000 you added is put to work at the next check.')
  rerender(plan(-250))
  expect(screen.getByText(/Nothing to do today/)).toHaveTextContent('The next check sells for the $250 you took out.')
})
