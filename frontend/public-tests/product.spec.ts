import { expect, test } from '@playwright/test'
import { readFileSync, readdirSync } from 'node:fs'

test('navigation, shared hero state, supported examples and history', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('console', (m) => {
    if (m.type() === 'error') errors.push(m.text())
  })
  await page.goto('./')
  await expect(page.locator('.intro .primary')).toBeInViewport()
  await expect(page.locator('nav a')).toHaveText([
    'Product',
    'Playground',
    'Use Cases',
    'Research',
    'Open Source',
    'About',
  ])
  for (const href of await page
    .locator('a[href^="#"]')
    .evaluateAll((links) => links.map((a) => a.getAttribute('href')!))) {
    if (href !== '#') await expect(page.locator(href)).toHaveCount(1)
  }
  await page.locator('.preview select').selectOption('16')
  await expect(page.locator('.readout')).toContainText('287')
  await page.locator('.intro .primary').click()
  await expect(page.locator('.metrics')).toContainText('287')
  await page.locator('nav a[href="#use-cases"]').click()
  await page.getByText('Inspect tool dependencies', { exact: false }).click()
  await expect(page.locator('#workflows')).toBeInViewport()
  await expect(page.getByLabel('Infrastructure')).toHaveValue('engineering-tools')
  await page.goBack()
  await expect(page.locator('.preview select')).toHaveValue('16')
  await expect(page.getByLabel('Infrastructure')).toHaveValue('invoice-inference')
  await page.locator('.watch').click()
  await expect(page.locator('.poster')).toBeInViewport()
  await expect(page.locator('video')).toHaveCount(0)
  await page.locator('.intro a[href="#design-partners"]').click()
  await expect(page.locator('#contact')).toBeInViewport()
  expect(errors).toEqual([])
})

test('production pilot drafts stay local and exclude test addresses', async ({ page, context, baseURL }) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write'])
  const unexpected: string[] = []
  page.on('request', (r) => {
    if (!r.url().startsWith(baseURL!) || r.method() !== 'GET' || r.url().includes('/api/'))
      unexpected.push(r.url())
  })
  for (const file of readdirSync('dist/assets').filter((f) => f.endsWith('.js'))) {
    expect(readFileSync('dist/assets/' + file, 'utf8').includes('test-only@example.com')).toBe(false)
  }
  await page.goto('./')
  await page.locator('.pilot').click()
  await expect(page.locator('form')).toHaveCount(0)
  for (const topic of ['Discuss your workload', 'Become a design partner']) {
    await page.getByRole('button', { name: topic }).click()
    await expect(page.locator('.draft')).toContainText(topic)
    const mail = page.locator('a[href^="mailto:"]')
    if (await mail.count()) {
      const url = new URL((await mail.getAttribute('href'))!)
      expect(url.pathname).not.toMatch(/example.com|noreply/i)
      expect(url.searchParams.get('subject')).toContain(topic)
      expect(url.searchParams.get('body')).toContain('approximate workload volume')
    } else {
      await expect(page.locator('.draft a')).toHaveAttribute('href', 'https://github.com/OmieChoudhary')
      await page.getByText('Copy draft', { exact: true }).click()
      await expect(page.getByText('Draft copied')).toBeVisible()
      expect(await page.evaluate(() => navigator.clipboard.readText())).toContain(topic)
    }
  }
  expect(await page.evaluate(() => localStorage.length + sessionStorage.length)).toBe(0)
  expect(unexpected).toEqual([])
})

test('narrow layouts and keyboard menu', async ({ page }) => {
  for (const [width, height] of [
    [1440, 900],
    [1280, 800],
    [820, 1024],
    [390, 844],
  ]) {
    await page.setViewportSize({ width, height })
    await page.goto('./')
    await expect(page.locator('.intro .primary')).toBeInViewport()
    await expect(page.locator('.preview')).toBeInViewport()
    if (width <= 820) {
      await page.locator('.mobile').press('Enter')
      await page.keyboard.press('Tab')
      await expect(page.locator('nav a').first()).toBeFocused()
      await page.keyboard.press('Escape')
      await expect(page.locator('.mobile')).toBeFocused()
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
  }
})

test('each withheld result stays missing in the hero, chart and table', async ({ page }) => {
  for (const [topology, workers] of [
    ['invoice-inference', 6],
    ['invoice-inference', 8],
    ['invoice-shared', 8],
  ]) {
    await page.goto('./?topology=' + topology + '&agents=32&workers=' + workers + '#playground')
    await expect(page.locator('.readout')).toContainText('—')
    await expect(page.locator('.results p[role=status]')).toContainText('500-workflow limit')
    await page.locator('.results summary').click()
    await expect(page.locator('tbody tr:last-child td:last-child')).toHaveText('—')
  }
})

test('mobile workflow supports overview, readable steps and retry inspection', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('./#workflows')
  const map = page.locator('.graph-shell')
  await page.getByText('Fit full workflow').click()
  expect(await map.evaluate((e) => e.clientWidth === e.scrollWidth)).toBe(true)
  await page.getByText('Enlarge steps').click()
  expect(await map.evaluate((e) => e.clientWidth < e.scrollWidth)).toBe(true)
  await page.getByLabel('Workflow step').selectOption('erp')
  await expect(page.locator('aside')).toContainText('backoff')
  await expect(page.locator('.picked')).toBeInViewport()
})
