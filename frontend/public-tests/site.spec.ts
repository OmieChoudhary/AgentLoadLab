import { test, expect } from './safe-test'
import { readFileSync, existsSync } from 'node:fs'
import type { Matrix } from '../src/site/provider'

const matrix: Matrix = JSON.parse(readFileSync('site/generated/forecasts.json', 'utf8'))

test('complete grid with explicit B3 settings and only the registered worker override', () => {
  expect(matrix.grid).toEqual([2, 4, 6, 8, 12, 16, 24, 32])
  expect(matrix.workers).toEqual([1, 2, 3, 4, 6, 8])
  expect(Object.fromEntries(Object.entries(matrix.demos).map(([k, d]) => [k, d.service]))).toEqual({
    'invoice-erp': 'erp',
    'invoice-inference': 'llm',
    'invoice-shared': 'api',
    'engineering-inference': 'inference',
    'engineering-tools': 'metadata',
    'support-api': 'shared-api',
    'support-retrieval': 'retrieval',
  })
  const guarded = []
  let predicted = 0
  for (const [topology, demo] of Object.entries(matrix.demos)) {
    expect(demo).toMatchObject({
      request: { origin: 'simulated', regime: 'gray', simulation: { seed: 9017 }, replay_timing: 'declared' },
    })
    expect(Object.keys(demo.curves).map(Number)).toEqual(matrix.workers)
    for (const workers of matrix.workers) {
      const curve = demo.curves[workers]
      expect(curve.digest).toBeTruthy()
      expect(curve.settings).toMatchObject({
        method: 'B3',
        size: 25,
        topology,
        p95_limit_ms: 180,
        grid: matrix.grid,
      })
      expect(curve.settings.overrides).toEqual(
        workers === demo.initialWorkers
          ? []
          : [expect.objectContaining({ kind: 'workers', target: demo.service, value: workers })],
      )
      expect(curve.points.map((p) => p.n)).toEqual(matrix.grid)
      for (const p of curve.points) {
        if (p.status === 'predicted') {
          expect([p.throughput, p.mean, p.p95].every((x) => x != null && Number.isFinite(x) && x >= 0)).toBe(
            true,
          )
          predicted++
        } else {
          expect(p).toMatchObject({
            status: 'guard_termination',
            reasons: ['offer_budget_exhausted'],
            throughput: null,
            mean: null,
            p95: null,
          })
          guarded.push([topology, workers, p.n])
        }
      }
    }
  }
  expect(predicted).toBe(333)
  expect(guarded).toEqual([
    ['invoice-inference', 6, 32],
    ['invoice-inference', 8, 32],
    ['invoice-shared', 8, 32],
  ])
})

test('comparison, metric switches, keyboard graph, copy and refresh', async ({ page, context, baseURL }) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write'])
  const requests: string[] = []
  page.on('request', (r) => requests.push(r.url()))
  await page.goto('./')
  const metrics = page.locator('.metrics')
  for (const value of ['155', 'From 96', '61.5%', '50 ms', 'From 80', '37.5%'])
    await expect(metrics).toContainText(value)
  await page.getByRole('button', { name: /Mean latency/ }).click()
  await expect(page.locator('.chartTitle')).toContainText('Mean latency')
  await page.getByRole('button', { name: /P95 latency/ }).click()
  await expect(page.locator('.plot')).toContainText('180 ms')
  await page.locator('.graph-node').first().press('Enter')
  await expect(page.locator('aside select')).toHaveValue('auth')
  await page.getByRole('group', { name: 'Concurrent agents' }).getByText('32', { exact: true }).click()
  await page.getByRole('group', { name: 'LLM workers' }).getByText('6', { exact: true }).click()
  await expect(page.getByRole('status').filter({ hasText: 'withheld' })).toBeVisible()
  await expect(metrics.locator('strong').first()).toContainText('—')
  await page.getByRole('button', { name: 'Share scenario' }).click()
  await expect(page.getByText('Copied')).toBeVisible()
  const link = await page.evaluate(() => navigator.clipboard.readText())
  expect(link).toBe(baseURL + '?topology=invoice-inference&agents=32&workers=6#playground')
  await page.goto(link)
  await page.reload()
  await expect(page.locator('.bar')).toBeInViewport()
  await expect(metrics.locator('strong').first()).toContainText('—')
  await page.locator('.bar').getByText('Reset').click()
  await expect(metrics).toContainText('155')
  expect(requests.some((url) => url.includes('/api/') || url.includes('.mp4'))).toBe(false)
})

test('reject unsupported links and handle missing data', async ({ page }) => {
  for (const query of ['agents=3', 'workers=5', 'topology=constructor', 'agents=2&agents=4']) {
    await page.goto('./?' + query)
    await expect(page.getByText('Unsupported scenario')).toBeVisible()
    await expect(page.locator('.metrics')).toHaveCount(0)
  }
  await page.getByText('Restore default scenario').click()
  await expect(page.locator('.metrics')).toBeVisible()
  await page.route('**/forecasts*.json', (r) => r.abort())
  await page.reload()
  await expect(page.getByRole('alert')).toContainText('could not load')
})

test('historical comparison, reports, captioned video and documentation', async ({ page }) => {
  await page.goto('./#research')
  const finding = page.locator('.finding')
  await expect(finding).toBeInViewport()
  for (const text of ['NO-GO', '250 ms', '271.9 ms', '31.76 ms', '240.2 ms'])
    await expect(finding).toContainText(text)
  await page.getByText('B4 simulation', { exact: true }).click()
  await expect(finding).toContainText('31.91 ms')
  await expect(page.locator('article a')).toHaveCount(4)
  for (const url of await page
    .locator('a[href*="/blob/main/"]')
    .evaluateAll((links) => links.map((a) => (a as HTMLAnchorElement).pathname))) {
    expect(existsSync('../' + url.split('/blob/main/')[1])).toBeTruthy()
  }
  await page.goto('./#demo')
  await page.getByRole('button', { name: 'Play captioned demo' }).click()
  await expect
    .poll(() => page.locator('video').evaluate((v) => (v as HTMLVideoElement).currentTime))
    .toBeGreaterThan(0)
  await expect
    .poll(() => page.locator('video').evaluate((v) => Math.round((v as HTMLVideoElement).duration)))
    .toBe(85)
  await page.goto('./#documentation')
  await expect(page.locator('pre')).toBeInViewport()
})

test('mobile menu and every topology at phone width', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('./')
  await page.getByRole('button', { name: 'Menu' }).click()
  await page.locator('nav').getByText('Playground').click()
  await expect(page.locator('.bar')).toBeInViewport()
  for (const [key, d] of Object.entries(matrix.demos)) {
    await page.locator('.inputs select').first().selectOption(d.family)
    await page.getByLabel('Infrastructure').selectOption(key)
    await expect(page.locator('.metrics strong').first()).toContainText(
      String(d.curves[3].points[3].throughput),
    )
    await expect(page.locator('#workflows')).toContainText(d.label)
    expect(await page.evaluate(() => document.body.scrollWidth)).toBe(390)
  }
})
