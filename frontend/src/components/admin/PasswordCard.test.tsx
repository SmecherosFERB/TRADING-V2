import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'
import * as api from '../../lib/api'
import { ToastProvider } from '../Toast'
import { PasswordCard } from './PasswordCard'

const show = () => render(<QueryClientProvider client={new QueryClient()}><ToastProvider><PasswordCard /></ToastProvider></QueryClientProvider>)
afterEach(() => vi.restoreAllMocks())

it('sets a password only when it is long enough and typed twice the same', async () => {
  vi.spyOn(api, 'getAccess').mockResolvedValue({ password: false })
  const set = vi.spyOn(api, 'setPassword').mockResolvedValue({ password: true })
  show()
  const save = await screen.findByRole('button', { name: 'Set the password' })
  expect(screen.queryByLabelText('Present password')).toBeNull()
  await userEvent.type(screen.getByLabelText(/^New password/), 'correct horse')
  await userEvent.type(screen.getByLabelText(/^The new one again/), 'correct hors')
  expect(save).toBeDisabled()
  expect(screen.getByText('The two are different')).toBeInTheDocument()
  await userEvent.type(screen.getByLabelText(/^The new one again/), 'e')
  await userEvent.click(save)
  expect(set).toHaveBeenCalledWith({ new: 'correct horse', current: '' })
})

it('asks for the present one before it changes or removes it', async () => {
  vi.spyOn(api, 'getAccess').mockResolvedValue({ password: true })
  const set = vi.spyOn(api, 'setPassword').mockRejectedValueOnce(new Error('That is not the present password')).mockResolvedValue({ password: false })
  show()
  const remove = await screen.findByRole('button', { name: 'Remove it' })
  expect(remove).toBeDisabled()
  await userEvent.type(screen.getByLabelText('Present password'), 'correct horse')
  await userEvent.click(remove)
  expect(set).toHaveBeenCalledWith({ new: '', current: 'correct horse' })
  expect(await screen.findByText('That is not the present password')).toBeInTheDocument()
})
