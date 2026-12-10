import { afterEach, expect, test } from 'vitest'
import { currentTheme, setTheme } from './theme'

afterEach(() => { localStorage.clear(); document.documentElement.className = '' })

test('the chosen theme is kept and put on the page', () => {
  setTheme('light')
  expect(currentTheme()).toBe('light')
  expect(document.documentElement.classList.contains('light')).toBe(true)
  setTheme('dark')
  expect(localStorage.getItem('tv2-theme')).toBe('dark')
  expect(document.documentElement.classList.contains('light')).toBe(false)
})

test('with no choice the system preference decides (dark when unknown)', () => {
  expect(currentTheme()).toBe('dark')
})
