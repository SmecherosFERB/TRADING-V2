import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'
import { fakeExchanges, fakeRegime, newBot, state as botState } from './fake-market'

// The Crypto Pro page (frontend/public/crypto-pro/index.html) in the real app, with fake market data.
// The page's own top-level variables (let/const, not on window), used inside page.evaluate:
declare const simState: any, state: any, PRO_BRIDGE: any

const page$ = (bot: string) => `/crypto-pro/index.html?bot=${bot}`
/** The page finished starting: restored its bot from the server and ran its first analysis. */
const ready = (page: Page) => expect.poll(() => page.evaluate(() => state.lastUpdate > 0)).toBe(true)
const sim = (page: Page) => page.evaluate(() => {
  const p = simState.position
  return p && { symbol: p.symbol, dir: p.direction, size: p.size, scan: p.scan, regime: p.regime, sl: p.sl, tp1: p.tp1 }
})
const SCORE_SETTINGS = { autoTrade: true, leverage: 10, buyThreshold: 1.5, sellThreshold: -0.8, minConfidence: 40 }

test('multi-coin scan trades the strongest signal the regime filter allows, and saves the trade context', async ({ page, request }) => {
  const bot = await newBot(request, 'Scan', 'default', { ...SCORE_SETTINGS, multiCoin: true, regimeFilter: 'noLongs', scanCoins: 'BTCUSDT,ETHUSDT,SOLUSDT' })
  await fakeExchanges(page)
  await fakeRegime(page, 'Risk-off')
  await page.goto(page$(bot))
  await expect.poll(() => sim(page)).toMatchObject({ symbol: 'BTCUSDT', dir: -1, scan: true, regime: 'Risk-off' })
  // SOL had the stronger signal, but it is a long in Risk-off
  await expect(page.locator('#scanBody tr', { hasText: 'SOL' })).toContainText('longs blocked')
  await expect(page.locator('#regimeLine')).toContainText('Risk-off · longs blocked')
  await page.evaluate(() => (window as any).closeSimTrade((window as any).freshPrice('BTCUSDT'), 'FORCE_CLOSE'))
  await expect.poll(async () => {
    const g = (await (await request.get(`/api/pro/bots/${bot}/breakdown`)).json()).groups
    return { mode: g.mode.map((r: any) => r.key), regime: g.regime.map((r: any) => r.key) }
  }).toEqual({ mode: ['Multi-coin scan'], regime: ['Risk-off'] })
})

test('with the regime filter off the strongest signal trades', async ({ page, request }) => {
  const bot = await newBot(request, 'Scan off', 'default', { ...SCORE_SETTINGS, multiCoin: true, regimeFilter: 'off', scanCoins: 'BTCUSDT,ETHUSDT,SOLUSDT' })
  await fakeExchanges(page)
  await fakeRegime(page, 'Risk-off')
  await page.goto(page$(bot))
  await expect.poll(() => sim(page)).toMatchObject({ symbol: 'SOLUSDT', dir: 1 })
})

test('MA crossover: opens at once, reverses at a candle close, waits after a manual close', async ({ page, request }) => {
  const bot = await newBot(request, 'Gold MA', 'gold_ma')
  const BAR = 900000
  let phase: 'up' | 'down' = 'up'
  let shift = 0
  const bars = () => {
    const end = Math.floor(Date.now() / BAR) * BAR + shift * BAR
    let p = 3700
    return Array.from({ length: 200 }, (_, i) => {
      p += phase === 'down' && i > 155 ? -6 : 1.5          // the last 45 bars fall: SMA 20 drops below SMA 60
      return [end - (199 - i) * BAR, p, p + 2, p - 2, p, 3]
    })
  }
  await fakeExchanges(page)
  await page.route('**/api/pro/gold/candles**', (r) => r.fulfill({ json: bars() }))
  await page.route('**/api/pro/gold/price', (r) => r.fulfill({ json: { price: bars().at(-1)![4], open: true } }))
  await page.goto(page$(bot))
  await expect.poll(() => sim(page)).toMatchObject({ symbol: 'XAUUSD', dir: 1, size: 10, sl: null, tp1: null })
  phase = 'down'; shift = 1
  await page.evaluate(() => (window as any).run())
  await expect.poll(() => sim(page)).toMatchObject({ dir: -1 })
  expect(await page.evaluate(() => simState.history.at(-1).reason)).toBe('REVERSE')
  await page.evaluate(() => (window as any).closeSimTrade((window as any).freshPrice('XAUUSD'), 'FORCE_CLOSE'))
  await page.evaluate(() => (window as any).run())
  await expect.poll(() => page.evaluate(() => state.whyNoTrade)).toContain('Waiting for the next candle close')
  expect(await sim(page)).toBeNull()
  shift = 2
  await page.evaluate(() => (window as any).run())
  await expect.poll(() => sim(page)).toMatchObject({ dir: -1 })
})

test('swap is charged per New York rollover, Mon–Fri, triple on Wednesday', async ({ page, request }) => {
  const bot = await newBot(request, 'Swap')
  await fakeExchanges(page)
  await page.goto(page$(bot))
  const r = await page.evaluate(() => {
    const w = window as any
    return { monThu: w.swapNights(Date.parse('2026-12-07T12:00:00-05:00'), Date.parse('2026-12-10T12:00:00-05:00')),
      friMon: w.swapNights(Date.parse('2026-12-04T12:00:00-05:00'), Date.parse('2026-12-07T12:00:00-05:00')),
      summer: new Date(w.nyRollover(2026, 6, 15)).toISOString(), winter: new Date(w.nyRollover(2026, 11, 15)).toISOString() }
  })
  expect(r).toEqual({ monThu: 5, friMon: 1, summer: '2026-07-15T21:00:00.000Z', winter: '2026-12-15T22:00:00.000Z' })
})

test('while the brain runs, a browser page is only a viewer and never trades', async ({ page, request }) => {
  const bot = await newBot(request, 'Viewer', 'default', SCORE_SETTINGS)
  await request.put(`/api/pro/bots/${bot}/state/view`, { data: { coin: 'SOLUSDT', tf: '5m', running: true } })  // SOL would BUY
  await request.post(`/api/pro/bots/${bot}/heartbeat`, { data: { id: 'another-brain', coin: 'SOLUSDT' } })
  await fakeExchanges(page)
  await page.goto(page$(bot))
  await expect(page.locator('#proBrainBar')).toBeVisible()
  expect(await page.evaluate(() => PRO_BRIDGE.mode)).toBe('viewer')
  await expect.poll(() => page.evaluate(() => state.lastAnalysis?.res?.decision)).toBe('BUY')
  await page.waitForTimeout(3000)
  expect(await sim(page)).toBeNull()
  expect((await botState(request, bot)).sim.position).toBeNull()
})

test('bots keep their own settings, even in the same browser', async ({ page, request }) => {
  const a = await newBot(request, 'A')
  const b = await newBot(request, 'B')
  await fakeExchanges(page)
  await page.goto(page$(a))
  await ready(page)
  await page.locator('#adminHeader').click()
  await page.locator('#adminTabs button[data-tab="size"]').click()
  const lev = page.locator('.admin-pane[data-pane="size"] input[data-set="leverage"]')
  await lev.fill('7')
  await lev.press('Tab')
  await expect.poll(async () => (await botState(request, a)).settings.leverage).toBe(7)
  expect((await botState(request, b)).settings.leverage).toBeUndefined()
  await page.goto(page$(b))
  await ready(page)
  await expect(page.locator('.sim-settings input[data-set="leverage"]')).toHaveValue('40')
})

test('switched off in Admin, paused, deleted or no bot: the page runs nothing and says why', async ({ page, request }) => {
  const bot = await newBot(request, 'Stops')
  await fakeExchanges(page)
  await page.route('**/api/pro/enabled', (r) => r.fulfill({ json: { enabled: false } }))
  await page.goto(page$(bot))
  await expect(page.getByText('Crypto Pro is switched off')).toBeVisible()
  expect(await page.evaluate(() => state.lastUpdate)).toBe(0)
  await page.unroute('**/api/pro/enabled')
  await request.patch(`/api/pro/bots/${bot}`, { data: { enabled: false } })
  await page.goto(page$(bot))
  await expect(page.getByText('This bot is paused')).toBeVisible()
  await request.delete(`/api/pro/bots/${bot}`)
  await page.goto(page$(bot))
  await expect(page.getByText('This bot was deleted')).toBeVisible()
  await page.goto('/crypto-pro/index.html')
  await expect(page.getByText('No bot chosen')).toBeVisible()
})

test('gold: XAU/USD from the app’s feed on 15-minute candles, not from Binance', async ({ page, request }) => {
  const bot = await newBot(request, 'Gold chart')
  const BAR = 900000
  const gold = () => { const end = Math.floor(Date.now() / BAR) * BAR; return Array.from({ length: 200 }, (_, i) => [end - (199 - i) * BAR, 3700 + i, 3702 + i, 3698 + i, 3700 + i, 2]) }
  let binanceGold = 0
  await fakeExchanges(page)
  page.on('request', (r) => { if (/binance.*XAUUSD/i.test(r.url())) binanceGold++ })
  await page.route('**/api/pro/gold/candles**', (r) => r.fulfill({ json: gold() }))
  await page.route('**/api/pro/gold/price', (r) => r.fulfill({ json: { price: 3899.5, open: true } }))
  await page.goto(page$(bot))
  await ready(page)
  await page.selectOption('#coin', 'XAUUSD')
  await expect(page.locator('#tf')).toHaveValue('15m')
  await expect(page.locator('#priceLabel')).toHaveText('XAU/USD')
  await expect(page.locator('#signalSub')).toContainText('Swissquote spot')
  await expect(page.locator('#priceMain')).toContainText('3,899')
  expect(binanceGold).toBe(0)
})

test('slow trend: buys a rising coin once without leverage or stop, and stays in cash on a falling one', async ({ page, request }) => {
  const bot = await newBot(request, 'Slow', 'slow_trend')
  await fakeExchanges(page)
  await page.goto(page$(bot))
  await ready(page)
  await expect(page.locator('#tf')).toHaveValue('1d')
  await page.selectOption('#coin', 'ETHUSDT')
  await expect.poll(() => page.evaluate(() => state.lastAnalysis?.symbol)).toBe('ETHUSDT')
  await page.evaluate(() => { if (simState.position) (window as any).closeSimTrade((window as any).freshPrice(simState.position.symbol), 'FORCE_CLOSE') })
  await expect.poll(() => page.evaluate(() => state.whyNoTrade)).toContain('LONG only')
  expect(await sim(page)).toBeNull()
  await page.selectOption('#coin', 'SOLUSDT')
  await expect.poll(() => sim(page), { timeout: 15_000 }).toMatchObject({ symbol: 'SOLUSDT', dir: 1, sl: null, tp1: null })
  expect(await page.evaluate(() => simState.position.leverage)).toBe(1)
})
