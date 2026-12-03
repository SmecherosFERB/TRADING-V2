import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { vi } from 'vitest'
import { Trash2 } from 'lucide-react'
import { Button, IconButton, ToggleChip } from './index'

test('ToggleChip exposes pressed state and count', async () => {
  const onClick = vi.fn()
  render(<ToggleChip pressed dot="green" count={3} onClick={onClick}>Confirmed</ToggleChip>)
  const b = screen.getByRole('button', { name: /Confirmed/ })
  expect(b).toHaveAttribute('aria-pressed', 'true')
  expect(b).toHaveTextContent('3')
  await userEvent.click(b)
  expect(onClick).toHaveBeenCalled()
})

test('IconButton has an accessible name and tooltip', () => {
  render(<IconButton label="Delete event" icon={Trash2} variant="danger" />)
  const b = screen.getByRole('button', { name: 'Delete event' })
  expect(b).toHaveAttribute('title', 'Delete event')
})

test('Button variants and sizes', () => {
  render(<><Button variant="secondary" size="sm">Small</Button><Button>Primary</Button></>)
  expect(screen.getByRole('button', { name: 'Small' }).className).toMatch(/h-8/)
  expect(screen.getByRole('button', { name: 'Small' }).className).toMatch(/border/)
  expect(screen.getByRole('button', { name: 'Primary' }).className).toMatch(/bg-emerald-500/)
  expect(screen.getByRole('button', { name: 'Primary' }).className).toMatch(/focus-visible:ring/)
})
