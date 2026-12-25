import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, it, vi } from 'vitest'
import { company, europe, undervalued } from '../../e2e/companies'
import * as api from '../lib/api'
import { Undervalued, ValuationCard } from './Undervalued'

afterEach(() => vi.restoreAllMocks())
const show = (el: React.ReactNode) => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter>{el}</MemoryRouter></QueryClientProvider>)

it('says first that the plan buys none of them, with the good and the bad years', async () => {
  vi.spyOn(api, 'getUndervalued').mockResolvedValue(undervalued as never)
  show(<Undervalued />)
  expect(await screen.findByRole('note')).toHaveTextContent(/not a part of your plan\. Cheap US stocks made 13\.6% a year since 1963 and all US stocks 10\.8%\. Since 2007 it was the other way round: 8\.9% against 10\.9%/)
  expect(within(screen.getByRole('list', { name: 'Undervalued stocks' })).getAllByRole('listitem')).toHaveLength(20)
})

it('opens a company with what $100 of it buys, its checks and its warnings', async () => {
  vi.spyOn(api, 'getUndervalued').mockResolvedValue(undervalued as never)
  show(<Undervalued />)
  await userEvent.click((await screen.findAllByRole('button', { name: /ABA/ }))[0])
  expect(screen.getByText('of profit a year').closest('li')).toHaveTextContent('$11.65 of profit a year')
  expect(screen.getByText(/Priced like the middle company/)).toHaveTextContent('it would cost $49.14 (+80%). A comparison, not a forecast')
  expect(screen.getByText(/fell 30% in a year/)).toBeInTheDocument()
  expect(screen.queryByText('Debt it could pay off')).not.toBeInTheDocument()                 // not asked of it
  expect(screen.getByRole('link', { name: /news of ABA/ })).toHaveAttribute('href', '/look?symbol=ABA&market=stocks')
})

it('shows the broken ones too, by sector, with how many checks they fail', async () => {
  vi.spyOn(api, 'getUndervalued').mockResolvedValue(undervalued as never)
  show(<Undervalued />)
  await userEvent.click(await screen.findByRole('button', { name: 'All the cheapest' }))
  expect(screen.getAllByText(/2 checks not passed/).length).toBeGreaterThan(5)
  await userEvent.selectOptions(screen.getByLabelText('Sector'), 'Finance')
  expect(within(screen.getByRole('list', { name: 'Undervalued stocks' })).getAllByRole('listitem')).toHaveLength(5)
})

it('can show only those that rise again', async () => {
  vi.spyOn(api, 'getUndervalued').mockResolvedValue(undervalued as never)
  show(<Undervalued />)
  await userEvent.click(await screen.findByRole('button', { name: 'Only those already rising' }))
  expect(within(screen.getByRole('list', { name: 'Undervalued stocks' })).getAllByRole('listitem')).toHaveLength(1)
})

it('has Europe too, each price in the money of its exchange, and one country at a time', async () => {
  const get = vi.spyOn(api, 'getUndervalued').mockImplementation(async (r) => (r === 'europe' ? europe : undervalued) as never)
  show(<Undervalued />)
  await userEvent.click(await screen.findByRole('button', { name: 'Europe' }))
  expect(await screen.findByText(/2,099 European companies compared/)).toBeInTheDocument()
  expect(screen.getByRole('note')).toHaveTextContent(/Cheap European stocks made 8\.1% a year since 1990 and all of Europe 7\.6%\. Since 2007 it was the other way round: 4\.7% against 5\.2%/)
  await userEvent.click(screen.getByRole('button', { name: /FGP\.L/ }))
  expect(screen.getByText(/a share, cheaper/)).toHaveTextContent('230.60p a share')
  await userEvent.selectOptions(screen.getByLabelText('Exchange in'), 'Romania')
  expect(get).toHaveBeenLastCalledWith('europe', 'Romania')
  expect(within(screen.getByRole('list', { name: 'Undervalued stocks' })).getAllByRole('listitem')).toHaveLength(1)
  await userEvent.click(screen.getByRole('button', { name: /EL\.RO/ }))
  expect(screen.getByText(/a share, cheaper/)).toHaveTextContent('49.70 RON a share')
  localStorage.clear()
})

it('follows the lists without judging them too early', async () => {
  vi.spyOn(api, 'getUndervalued').mockResolvedValue(undervalued as never)
  show(<Undervalued />)
  await userEvent.click(await screen.findByRole('button', { name: /How the lists did/ }))
  expect(screen.getByRole('row', { name: /December 2026/ })).toHaveTextContent('+1.2%+2.0%')
  expect(screen.getByRole('heading', { name: 'The stocks of January 2027, new on it: NEW' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'December 2026' }))
  expect(screen.getByRole('link', { name: 'GONE' })).toBeInTheDocument()
  expect(screen.getByText(/Too early to judge: it takes 12 monthly lists/)).toBeInTheDocument()
})

it('places one stock among all, and shows nothing for what is not compared', async () => {
  const get = vi.spyOn(api, 'getValuation').mockResolvedValue({ ...company('NVDA', null), peer_price: 200, as_of: '', region: 'us', compared: 1964, checks_named: undervalued.checks } as never)
  const { container, unmount } = show(<ValuationCard symbol="NVDA" />)
  expect(await screen.findByText(/Rather expensive: cheaper than 40% of 1,964 US companies, and than 90% of its sector\./)).toBeInTheDocument()
  expect(screen.getByText('more than double')).toBeInTheDocument()
  expect(screen.getByText(/no figure/)).toBeInTheDocument()
  expect(container).toHaveTextContent('−$20.20 of cash left over a year')
  unmount()
  get.mockRejectedValue(new Error('SPY is not compared'))
  const none = show(<ValuationCard symbol="SPY" />)
  await new Promise((r) => setTimeout(r, 30))
  expect(none.container).toBeEmptyDOMElement()
})
