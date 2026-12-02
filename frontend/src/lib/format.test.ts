import { fmtMoney, fmtPct, fmtPrice, fmtR } from './format'

test('fmtR uses sign, one decimal and ro-RO comma', () => {
  expect(fmtR(0.9)).toBe('+0,9R')
  expect(fmtR(-1.02)).toBe('-1,0R')
  expect(fmtR(null)).toBe('—')
})

test('fmtPrice scales decimals by magnitude', () => {
  expect(fmtPrice(60430.41)).toBe('60.430')
  expect(fmtPrice(351.194)).toBe('351,19')
  const tiny = fmtPrice(0.000123456)
  expect(tiny.replace(/[^1-9]/g, '').length).toBeGreaterThanOrEqual(3)
})

test('fmtPct and fmtMoney', () => {
  expect(fmtPct(0.61)).toBe('61%')
  expect(fmtPct(0.6123, 1)).toBe('61,2%')
  expect(fmtPct(undefined)).toBe('—')
  expect(fmtMoney(10000)).toMatch(/^10\.000/)
})
