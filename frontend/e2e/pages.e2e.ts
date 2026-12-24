import { expect, test } from '@playwright/test'

// Every page with demo data, at phone and desktop width: nothing sticks out past the page's margin, nothing crashes.
const APP = 'http://127.0.0.1:8014'

for (const [name, width] of [['phone', 390], ['desktop', 1280]] as const) {
  test(`every page fits a ${name}`, async ({ browser, request }) => {
    const page = await (await browser.newContext({ viewport: { width, height: 844 } })).newPage()
    const errors: string[] = []
    page.on('pageerror', (e) => errors.push(e.message))
    const id = (await (await request.get(`${APP}/api/signals`)).json())[0].id
    for (const path of [`/signal/${id}`, '/', '/positions', '/stats', '/stats?view=signals', '/trial', '/news', '/admin']) {
      await page.goto(APP + path)
      await expect(page.locator('main .surface').first()).toBeVisible()
      await expect(page.locator('main .animate-pulse')).toHaveCount(0, { timeout: 20_000 })
      const out = await page.evaluate(() => {
        const main = document.querySelector('main')!, margin = parseFloat(getComputedStyle(main).paddingRight)
        const edge = main.getBoundingClientRect().right - margin
        return [...main.querySelectorAll('.surface')].filter((e) => e.getBoundingClientRect().right > edge + 1).map((e) => (e as HTMLElement).innerText.slice(0, 40))
      })
      expect(out, `${path} at ${width}px`).toEqual([])
    }
    expect(errors).toEqual([])
  })
}
