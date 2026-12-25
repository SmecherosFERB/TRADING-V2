import { expect, test } from '@playwright/test'

const APP = 'http://127.0.0.1:8014'

test('money added is no profit, and a backup brings back what was removed after it', async ({ page }) => {
  const gain = async () => (await (await page.request.get(`${APP}/api/account/equity`)).json()).total_pnl   // in dollars
  await page.goto(APP)
  await page.getByRole('button', { name: 'I placed these' }).click()
  await page.getByRole('button', { name: 'Save these trades' }).click()
  await expect(page.getByText(/^\d+ trades? recorded$/)).toBeVisible()

  await page.goto(`${APP}/positions`)
  const before = await gain()
  await page.getByText('Money added or taken out').click()
  await page.getByLabel('Amount in $').fill('1,500')
  await page.getByRole('button', { name: 'Save', exact: true }).click()
  const entry = page.getByRole('button', { name: /^Remove \$1,500/ })
  await expect(entry).toBeVisible()
  expect(await gain()).toBeCloseTo(before, 2)

  await page.goto(`${APP}/admin?tab=health`)
  await page.getByRole('button', { name: 'Back up now' }).click()
  const link = page.getByRole('link', { name: /^Download the backup/ }).first()
  await expect(link).toBeVisible()
  const download = page.waitForEvent('download')
  await link.click()
  const file = await (await download).path()

  await page.goto(`${APP}/positions`)
  await page.getByText('Money added or taken out').click()
  await entry.click()
  await expect(entry).toHaveCount(0)

  await page.goto(`${APP}/admin?tab=health`)
  page.on('dialog', (d) => d.accept())
  await page.getByLabel('Backup file to restore').setInputFiles({ name: 'backup.zip', mimeType: 'application/zip', buffer: (await import('node:fs')).readFileSync(file) })
  await expect(page.getByText(/^Backup restored/)).toBeVisible()
  await page.goto(`${APP}/positions`)
  await page.getByText('Money added or taken out').click()
  await entry.click()                                 // it was back; leave the data as they were for the other tests
  await expect(entry).toHaveCount(0)
  expect((await page.request.delete(`${APP}/api/portfolios/trades/last`)).status()).toBeLessThan(300)
})

test('with a password every other device has to log in', async ({ browser }) => {
  const mine = await (await browser.newContext()).newPage(), other = await (await browser.newContext()).newPage()
  await mine.goto(`${APP}/admin?tab=connections`)
  await mine.getByLabel(/^New password/).fill('correct horse')
  await mine.getByLabel(/^The new one again/).fill('correct horse')
  await mine.getByRole('button', { name: 'Set the password' }).click()
  const remove = mine.getByRole('button', { name: 'Remove it' })
  await expect(remove).toBeVisible()
  try {
    expect((await other.request.get(`${APP}/api/positions`)).status()).toBe(401)
    await other.goto(`${APP}/positions`)
    await other.getByLabel('Password').fill('wrong one')
    await other.getByRole('button', { name: 'Log in' }).click()
    await expect(other.getByText('That is not the password.')).toBeVisible()
    await other.getByLabel('Password').fill('correct horse')
    await other.getByRole('button', { name: 'Log in' }).click()
    await expect(other.getByRole('heading', { name: 'My positions' })).toBeVisible()
  } finally {
    await mine.getByLabel('Present password').fill('correct horse')
    await remove.click()
    await expect(mine.getByRole('button', { name: 'Set the password' })).toBeVisible()
  }
  expect((await (await browser.newContext()).request.get(`${APP}/api/positions`)).status()).toBe(200)
})

test('five questions, a fee that is too much for the account, and the simple mix instead', async ({ page }) => {
  await page.goto(APP)
  await page.getByLabel('Money for the plan, in US dollars').fill('2500')
  await page.getByRole('button', { name: 'US or elsewhere' }).click()
  await page.getByLabel('Smallest fee per order, in dollars').fill('1,50')
  await page.getByRole('button', { name: 'Save my answers' }).click()
  const list = page.getByRole('table', { name: 'Trades to place' })
  try {
    await expect(page.getByText('Five questions before your first trades')).toHaveCount(0)
    await page.getByRole('button', { name: 'Use the simple 60/40' }).click()
    await expect(list.locator('tbody tr').filter({ hasText: 'Core book' })).toHaveCount(2)
    await expect(list).toContainText(/Buy IEF/)
    await expect(list).toContainText(/Buy SPY/)
    await expect(page.getByText(/simple 60\/40 costs about \$1\.50 a year/)).toBeVisible()
  } finally {                                         // as it was, for the other tests
    await page.request.put(`${APP}/api/admin/settings`, { data: { 'strategies.core_book.rules': 'trend', 'costs.per_order_usd': 0 } })
    await page.request.put(`${APP}/api/settings`, { data: { capital: 10000, setup_done: false } })
  }
})
