import { expect, test } from '@playwright/test'

test('a page left open during an update loads the new version instead of breaking', async ({ page }) => {
  let asked = 0                                       // the old version's file for Stats is no longer on the server
  await page.route('**/assets/Stats-*.js', (r) => (++asked === 1 ? r.fulfill({ status: 404, body: '' }) : r.continue()))
  await page.goto('http://127.0.0.1:8014/')
  await page.evaluate(() => { (window as any).old = true })
  const reloaded = page.waitForEvent('load')
  await page.getByRole('navigation', { name: 'Primary', exact: true }).getByRole('link', { name: 'Stats' }).click()
  await reloaded
  expect(asked).toBe(1)
  await expect(page.getByRole('heading', { name: 'Real signal accuracy' })).toBeVisible()
  expect(await page.evaluate(() => (window as any).old)).toBeUndefined()
})
