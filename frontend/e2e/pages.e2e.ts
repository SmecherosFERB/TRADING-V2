import { expect, test } from '@playwright/test'
import { company, undervalued } from './companies'

// Every page with demo data, from a narrow phone to a desktop: nothing sticks out past the page's margin, nothing in the header overlaps, nothing crashes.
const APP = 'http://127.0.0.1:8014'

for (const [name, width] of [['narrow phone', 320], ['phone', 390], ['tablet', 768], ['small laptop', 1024], ['desktop', 1280]] as const) {
  test(`every page fits a ${name}`, async ({ browser, request }) => {
    const page = await (await browser.newContext({ viewport: { width, height: 844 } })).newPage()
    const errors: string[] = []
    page.on('pageerror', (e) => errors.push(e.message))
    const link = `https://example.com/${'a-very-long-address-without-a-space'.replaceAll('-', '')}${'x'.repeat(60)}`          // posts are written by strangers
    await page.route('**/api/news/**', (r) => r.fulfill({ json: { fetched_at: new Date().toISOString(), cached: false, sources: [{ name: 'StockTwits', status: 'ok', count: 1 }],
      items: [{ platform: 'stocktwits', source: 'StockTwits', author: 'someone', title: `$NVDA ${link}`, text: `look ${link}`, url: link, published: new Date().toISOString(), tags: [], also_in: [] }] } }))
    await page.route('**/api/value?*', (r) => r.fulfill({ json: undervalued }))
    await page.route('**/api/value/*', (r) => r.fulfill({ json: { ...company('NVDA', null), as_of: undervalued.as_of, compared: 1964, checks_named: undervalued.checks } }))
    const id = (await (await request.get(`${APP}/api/signals`)).json())[0].id
    for (const path of [`/signal/${id}`, '/', '/positions', '/stats', '/stats?view=signals', '/trial', '/look', '/look?symbol=NVDA&market=stocks', '/admin', '/admin?tab=health', '/admin?tab=settings']) {
      await page.goto(APP + path)
      await expect(page.locator('main .surface').first()).toBeVisible()
      await expect(page.locator('main .animate-pulse')).toHaveCount(0, { timeout: 20_000 })
      const out = await page.evaluate(() => {
        const main = document.querySelector('main')!, margin = parseFloat(getComputedStyle(main).paddingRight)
        const edge = main.getBoundingClientRect().right - margin
        return [...main.querySelectorAll('.surface')].filter((e) => e.getBoundingClientRect().right > edge + 1).map((e) => (e as HTMLElement).innerText.slice(0, 40))
      })
      expect(out, `${path} at ${width}px`).toEqual([])
      expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), `${path} scrolls sideways at ${width}px`).toBeLessThanOrEqual(0)
      const overlap = await page.evaluate(() => {
        const bar = document.querySelector('header > div')!
        const seen = [...bar.querySelectorAll('nav a')].filter((a) => a.getBoundingClientRect().width > 0).at(-1) ?? bar.firstElementChild!
        return seen.getBoundingClientRect().right - bar.lastElementChild!.getBoundingClientRect().left
      })
      expect(overlap, `header at ${width}px`).toBeLessThanOrEqual(0)
    }
    expect(errors).toEqual([])
  })
}
