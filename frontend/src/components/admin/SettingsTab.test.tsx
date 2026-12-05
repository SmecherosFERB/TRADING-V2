import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { vi } from 'vitest'
import * as api from '../../lib/api'
import type { AdminField } from '../../lib/types'
import { SettingsTab } from './SettingsTab'

const fields: AdminField[] = [
  { key: 'odds.max_bars', group: 'Tracking', label: 'Maximum holding period', help: 'Exit after N bars.', type: 'int', min: 3, max: 120, unit: 'bars', value: 20, default: 20, overridden: false },
  { key: 'setups.enabled.vcp', group: 'Setups', label: 'VCP enabled', help: 'VCP.', type: 'bool', min: null, max: null, unit: '', value: true, default: true, overridden: false },
  { key: 'reddit.client_secret', group: 'News', label: 'Reddit app secret (optional)', help: 'Secret.', type: 'text', secret: true, min: null, max: null, unit: '', value: '•••• set', default: '', overridden: true },
  { key: 'plan.exit_mode', group: 'Plan', label: 'Exit rule', help: 'Exit.', type: 'choice', choices: ['fixed', 'partial_trail', 'trail_ema20', 'chandelier'], min: null, max: null, unit: '', value: 'fixed', default: 'fixed', overridden: false },
]

function setup() {
  vi.spyOn(api, 'getAdminSettings').mockResolvedValue(fields)
  render(<QueryClientProvider client={new QueryClient()}><SettingsTab /></QueryClientProvider>)
}

afterEach(() => vi.restoreAllMocks())

test('saves only changed keys', async () => {
  const put = vi.spyOn(api, 'putAdminSettings').mockResolvedValue(fields)
  setup()
  const input = await screen.findByLabelText('Maximum holding period')
  await userEvent.clear(input)
  await userEvent.type(input, '30')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(put).toHaveBeenCalledWith({ 'odds.max_bars': 30 }))
})

test('shows field errors from the server', async () => {
  vi.spyOn(api, 'putAdminSettings').mockRejectedValue(
    new api.ApiError(422, 'invalid', { errors: { 'odds.max_bars': 'Must be between 3 and 120' } }),
  )
  setup()
  const input = await screen.findByLabelText('Maximum holding period')
  await userEvent.clear(input)
  await userEvent.type(input, '500')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(await screen.findByText('Must be between 3 and 120')).toBeInTheDocument()
})

test('clearing a number field sends the empty value instead of 0', async () => {
  const put = vi.spyOn(api, 'putAdminSettings').mockResolvedValue(fields)
  setup()
  const input = await screen.findByLabelText('Maximum holding period')
  await userEvent.clear(input)
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(put).toHaveBeenCalledWith({ 'odds.max_bars': '' }))
})

test('choice settings use a dropdown and send the chosen value', async () => {
  const put = vi.spyOn(api, 'putAdminSettings').mockResolvedValue(fields)
  setup()
  await userEvent.selectOptions(await screen.findByLabelText('Exit rule'), 'partial_trail')
  await userEvent.click(screen.getByRole('button', { name: /Save/ }))
  await waitFor(() => expect(put).toHaveBeenCalledWith({ 'plan.exit_mode': 'partial_trail' }))
})

test('secret settings use a password box', async () => {
  setup()
  const box = await screen.findByLabelText('Reddit app secret (optional)')
  expect(box).toHaveAttribute('type', 'password')
})

test('search and "changed only" narrow the list', async () => {
  setup()
  await screen.findByLabelText('Maximum holding period')
  await userEvent.type(screen.getByRole('searchbox', { name: 'Search settings' }), 'holding')
  expect(screen.getByLabelText('Maximum holding period')).toBeInTheDocument()
  expect(screen.queryByLabelText('VCP enabled')).not.toBeInTheDocument()
  await userEvent.clear(screen.getByRole('searchbox', { name: 'Search settings' }))
  await userEvent.click(screen.getByRole('button', { name: /Changed only/ }))
  expect(screen.getByLabelText('Reddit app secret (optional)')).toBeInTheDocument()
  expect(screen.queryByLabelText('Maximum holding period')).not.toBeInTheDocument()
  expect(screen.getByText('1 of 4 settings')).toBeInTheDocument()
})
