import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { mkdtemp, mkdir, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { chromium } from 'playwright'

const url = new URL(process.env.DASHBOARD_URL ?? 'http://127.0.0.1:8791/')
assert(url.protocol === 'http:' && ['127.0.0.1', 'localhost'].includes(url.hostname))
const dir = resolve(process.argv[2] ?? 'docs/images')
await mkdir(dir, { recursive: true })
const temp = await mkdtemp(join(tmpdir(), 'agentloadlab-demo-'))
const browser = await chromium.launch({ channel: process.env.AGENTLOADLAB_BROWSER === 'default' ? undefined : 'chrome' })
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
const frames = []

async function view(id, heading) {
  await page.goto(new URL(`#${id}`, url).href)
  await page.getByRole('heading', { name: heading, exact: true }).waitFor()
  await page.evaluate(() => document.fonts.ready)
}

async function screenshot(name, seconds = 0) {
  await page.screenshot({ path: join(dir, `dashboard-${name}.png`), animations: 'disabled' })
  if (seconds) await frame(seconds)
}

async function frame(seconds) {
  const name = `frame-${frames.length}.png`
  await page.screenshot({ path: join(temp, name), animations: 'disabled' })
  frames.push({ name, seconds })
}

try {
  await view('overview', 'Forecast how your AI agents scale.')
  await screenshot('overview', 2.5)
  await page.getByRole('banner').getByLabel('Infrastructure topology').selectOption('invoice-inference')
  await page.getByText('Forecast throughput', { exact: true }).waitFor()
  await frame(2.5)

  await page.getByRole('button', { name: 'Scale playground' }).click()
  await page.getByRole('heading', { name: 'Scale playground', exact: true }).waitFor()
  await page.getByLabel('Candidate grid').fill('2,4,8,12')
  await page.getByLabel('Service', { exact: true }).selectOption('llm')
  await screenshot('playground', 2.5)
  await page.getByLabel('Service workers').fill('3')
  await page.getByLabel('Service workers').press('Tab')
  await frame(1.5)
  const forecast = page.waitForResponse(r => r.url().endsWith('/api/forecast') && r.ok())
  await page.getByRole('button', { name: 'Run forecast' }).click()
  const data = await (await forecast).json()
  const point = rows => rows.find(p => p.n === 8)
  assert.deepEqual([point(data.baseline).throughput, point(data.scenario).throughput], [96,155])
  assert.deepEqual([point(data.baseline).p95,point(data.scenario).p95], [80,50])
  await page.getByText('Hypothetical', { exact: true }).first().waitFor()
  await screenshot('scenario', 4)
  await page.getByRole('row').filter({ hasText: '155.00' }).scrollIntoViewIfNeeded()
  await frame(3.5)
  await view('workflow', 'Workflow explorer')
  await page.getByRole('button', { name: 'Inspect Llm', exact: true }).click()
  await screenshot('workflow', 3.5)

  await view('advisor', 'Scaling advisor')
  await page.getByRole('button', { name: 'Evaluate advice' }).click()
  await page.locator('.decision-head').waitFor()
  await screenshot('advisor')
  await view('research', 'Research & benchmarks')
  await page.getByText('Registered operational verdict · NO-GO').waitFor()
  await screenshot('research')
  await view('inspector', 'Trace & evidence inspector')
  await page.getByText('Timed attempts', { exact: true }).waitFor()
  await screenshot('inspector')

  const timeline = frames.flatMap(({name,seconds})=>[`file '${name}'`,`duration ${seconds}`])
  timeline.push(`file '${frames.at(-1).name}'`)
  await writeFile(join(temp, 'timeline.txt'), timeline.join('\n') + '\n')
  execFileSync('ffmpeg', ['-hide_banner','-loglevel','error','-y','-f','concat','-safe','1','-i','timeline.txt',
    '-filter_complex','fps=4,scale=960:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96[p];[b][p]paletteuse=dither=bayer',
    '-loop','0',join(dir,'dashboard-demo.gif')], {cwd:temp,stdio:'inherit'})
  console.log('Confirmed N=8: 96 → 155 workflows/s; P95 80 → 50 ms.')
} finally {
  await browser.close()
  await rm(temp, { recursive: true, force: true })
}
