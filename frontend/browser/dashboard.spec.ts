import { mkdir, readFile } from 'node:fs/promises'
import { expect, test } from '@playwright/test'

test('forecast, research, graph, advice and artifact journeys', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', e => errors.push(e.message))
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Forecast how your AI agents scale.' })).toBeVisible()
  await expect(page.getByText('96.0', { exact: false }).first()).toBeVisible()
  for (const family of ['support-rag', 'engineering-agent', 'invoice']) {
    await page.getByLabel('Workflow family').selectOption(family)
    await expect(page.getByRole('heading', { name: 'Throughput vs. concurrency' })).toBeVisible()
  }
  await page.getByRole('banner').getByLabel('Infrastructure topology').selectOption('invoice-inference')
  const nav = page.getByRole('navigation', { name: 'Main navigation' })
  await nav.getByRole('link', { name: 'Scale Playground' }).click()
  await page.getByLabel('Candidate grid').fill('2,4,8,12')
  await page.getByLabel('Current concurrency', { exact: true }).selectOption('12')
  await page.getByLabel('Service', { exact: true }).selectOption('llm')
  await page.getByLabel('Service workers').fill('3')
  await page.getByLabel('Service workers').press('Tab')
  await expect(page.getByText('Pending settings.')).toBeVisible()
  await page.getByRole('button', { name: 'Run forecast' }).click()
  await expect(page.getByText('Hypothetical', { exact: true }).first()).toBeVisible()
  await expect(page.getByText('Pending settings.')).toHaveCount(0)
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Export JSON' }).click()
  const file = await download
  expect(file.suggestedFilename()).toBe('agentloadlab-scenario.json')
  const exported = JSON.parse(await readFile((await file.path())!, 'utf-8'))
  expect(exported.baseline.find((p: {n: number}) => p.n === 8).throughput).toBe(96)
  expect(exported.scenario.find((p: {n: number}) => p.n === 8).throughput).toBe(155)
  const screenshots = process.env.AGENTLOADLAB_SCREENSHOTS
  if (screenshots) {
    await mkdir(screenshots, {recursive: true})
    await page.screenshot({path:`${screenshots}/scenario-comparison.png`,animations:'disabled'})
  }
  await page.getByRole('button', { name: 'Reset' }).click()
  await expect(page.getByLabel('Candidate grid')).toHaveValue('2, 4, 6, 8, 12, 16, 24, 32')
  await nav.getByRole('link', { name: 'Workflow Explorer' }).click()
  await page.getByRole('button', { name: 'Inspect Erp', exact: true }).click()
  await expect(page.getByText('Intrinsic hold')).toBeVisible()
  await page.getByRole('button', { name: 'Zoom in' }).click()
  await page.getByRole('button', { name: 'Fit graph' }).click()
  await nav.getByRole('link', { name: 'Scaling Advisor' }).click()
  await page.getByRole('button', { name: 'Evaluate advice' }).click()
  await expect(page.locator('.decision-head')).toBeVisible()
  await expect(page.locator('.decision-head')).not.toContainText(/abstain/i)
  await page.getByLabel('Withhold observed P95').check()
  await page.getByRole('button', { name: 'Evaluate advice' }).click()
  await expect(page.locator('.decision-head')).toContainText(/abstain/i)
  await nav.getByRole('link', { name: 'Research & Benchmarks' }).click()
  await expect(page.getByText('Registered operational verdict · NO-GO')).toBeVisible()
  for (const name of ['Original invoice pilot','Workflow generalization','Scaling advisor evaluation','Invoice operational follow-up']) {
    await page.getByRole('button',{name,exact:true}).click()
    await expect(page.getByRole('heading',{name,exact:true})).toBeVisible()
  }
  await nav.getByRole('link', { name: 'Trace & Evidence Inspector' }).click()
  await expect(page.getByText('Timed attempts',{exact:true})).toBeVisible()
  await page.getByLabel('Example',{exact:true}).selectOption('evidence')
  await expect(page.getByText('Validated report fields')).toBeVisible()
  await page.getByLabel('Artifact file').setInputFiles({name:'bad.json',mimeType:'application/json',buffer:Buffer.from('{"bad":true}')})
  await page.getByRole('button',{name:'Validate artifact'}).click()
  await expect(page.getByRole('alert')).toContainText('Invalid input')
  const sample = await page.request.get('/api/examples/calibration-invoice-inference-25')
  await page.getByLabel('Artifact file').setInputFiles({name:'features.json',mimeType:'application/json',buffer:await sample.body()})
  await page.getByRole('button',{name:'Validate artifact'}).click()
  await expect(page.getByText('Timed attempts',{exact:true})).toBeVisible()
  expect(errors).toEqual([])
})

test('visual matrix is responsive', async ({ page }) => {
  const dir = process.env.AGENTLOADLAB_SCREENSHOTS
  if (dir) await mkdir(dir, { recursive: true })
  for (const [width, height] of [[1440,900], [1280,800], [820,1024], [390,844]]) {
    await page.setViewportSize({width,height})
    for (const [key, name] of [
      ['overview','Forecast how your AI agents scale.'],['playground','Scale playground'],['workflow','Workflow explorer'],
      ['advisor','Scaling advisor'],['research','Research & benchmarks'],['inspector','Trace & evidence inspector'],
    ]) {
      await page.goto(`/#${key}`)
      await expect(page.getByRole('heading',{name,exact:true})).toBeVisible()
      await page.evaluate(() => document.fonts.ready.then(() => true))
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), `${key} at ${width}`).toBe(true)
      if (dir) await page.screenshot({path:`${dir}/${key}-${width}.png`,animations:'disabled'})
    }
  }
  await page.getByRole('button',{name:'Use light theme'}).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme','light')
})

test('request failures retain the last forecast and a reset cancels stale updates', async ({ page }) => {
  await page.goto('/#playground')
  await expect(page.getByRole('heading', { name: 'Scale playground', exact: true })).toBeVisible()
  await page.route('**/api/forecast', async route => {
    await new Promise(resolve => setTimeout(resolve, 200))
    await route.fulfill({ status: 422, json: { error: 'This test request failed.' } })
  })
  await page.getByRole('button', { name: 'Run forecast' }).click()
  await expect(page.getByRole('alert')).toContainText('This test request failed.')
  await expect(page.getByRole('heading', { name: 'Throughput vs. concurrency' })).toBeVisible()
  await page.getByRole('button', { name: 'Run forecast' }).click()
  await expect(page.getByRole('button', {name:'Cancel request'})).toBeVisible()
  await page.getByRole('button', { name: 'Reset' }).click()
  await expect(page.getByRole('alert')).toHaveCount(0)
  await expect(page.getByLabel('Candidate grid')).toHaveValue('2, 4, 6, 8, 12, 16, 24, 32')
})
