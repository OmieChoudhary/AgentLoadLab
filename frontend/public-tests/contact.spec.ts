import { test, expect } from './safe-test'
import type { Page } from '@playwright/test'
import { loadEnv } from 'vite'
import { formEndpoint, approvedId } from '../src/site/inquiry'

const enabled = !!formEndpoint(loadEnv('production', 'site').VITE_FORMSPREE_FORM_ID)
const endpoint = 'https://formspree.io/f/' + approvedId
const personal = ['Test Visitor', 'visitor@example.org', 'Sample Org', 'Synthetic workload question']

async function fill(page: Page) {
  for (const [i, key] of ['name', 'email', 'organization', 'message'].entries())
    await page.locator('#contact-' + key).fill(personal[i])
}

test('build configuration controls availability', async ({ page }) => {
  await page.goto('./#contact')
  await expect(page.locator('#contact form')).toHaveCount(enabled ? 1 : 0)
  if (!enabled)
    await expect(page.locator('.inquiry a').first()).toHaveAttribute(
      'href',
      'https://github.com/OmieChoudhary',
    )
})

test.describe('configured form', () => {
  test.skip(!enabled, 'No approved form ID in this build')

  for (const path of ['playground', 'regression', 'media', 'mobile']) {
    test(path + ' journey to a confirmed inquiry', async ({ page }) => {
      let count = 0
      await page.route(endpoint, (route) => {
        count++
        return route.fulfill({ json: { ok: true } })
      })
      const mobile = path === 'mobile'
      if (mobile) await page.setViewportSize({ width: 390, height: 844 })
      await page.goto(path === 'media' ? './?inquiry=media#contact' : './')
      if (path === 'regression' || mobile) {
        if (mobile) await page.locator('.mobile').click()
        await page.locator('nav a[href="#product"]').click()
        await expect(page.locator('.pillars')).toContainText('Planned')
      }
      if (path === 'regression') {
        await page.locator('.pillars a[href="#design-partners"]').click()
        await expect(page.locator('#design-partners')).toBeInViewport()
        await page.locator('#design-partners a[href="?inquiry=regression#contact"]').click()
      } else if (path === 'media') {
        await expect(page.locator('#contact-title')).toContainText('Media')
      } else {
        await page.locator(mobile ? '.pillars a[href="#playground"]' : '.intro .primary').click()
        const choices = page.locator('.choices')
        await choices.first().getByText('16', { exact: true }).click()
        await choices.last().getByText('4', { exact: true }).click()
        await expect(page.locator('.metrics')).toContainText('306')
        await page.locator('.pilot').click()
      }
      const topic = path === 'regression' || path === 'media' ? path : 'pilot'
      await expect(page.locator('#contact-inquiry')).toHaveValue(topic)
      await fill(page)
      expect(count).toBe(0)
      await page.getByText('Send inquiry').click()
      await expect(page.locator('#contact')).toContainText('Thank you')
      expect(count).toBe(1)
    })
  }

  test('contextual links keep scenario and unsent text', async ({ page }) => {
    await page.goto('./?topology=invoice-erp&agents=8&workers=3&inquiry=unknown#contact')
    const select = page.locator('#contact-inquiry')
    await expect(select).toHaveValue('')
    await fill(page)
    for (const [label, value] of [
      ['Discuss a Pilot', 'pilot'],
      ['Become a design partner', 'pilot'],
      ['Discuss your workload →', 'capacity'],
      ['Discuss a regression-testing pilot →', 'regression'],
      ['Research collaboration', 'research'],
      ['Media inquiry', 'media'],
      ['Speaking opportunity', 'speaking'],
      ['Contact', ''],
    ]) {
      await page.getByRole('link', { name: label, exact: true }).first().click()
      await expect(select).toHaveValue(value)
      await expect(page.locator('#contact')).toBeInViewport()
      expect(page.url()).toContain('topology=invoice-erp&agents=8&workers=3')
    }
    await page.goBack()
    await expect(select).toHaveValue('speaking')
    await expect(page.locator('#contact-message')).toHaveValue(personal[3])
  })

  test('a filled honeypot blocks submission without false success', async ({ page }) => {
    await page.goto('./?inquiry=media#contact')
    await fill(page)
    await page.locator('[name=_gotcha]').evaluate((node) => ((node as HTMLInputElement).value = 'trap'))
    await page.getByText('Send inquiry').click()
    await expect(page.locator('#contact [role=alert]')).toContainText('check')
    await expect(page.locator('#contact-message')).toHaveValue(personal[3])
  })

  for (const [width, height] of [
    [1440, 900],
    [1280, 800],
    [820, 1024],
    [390, 844],
  ]) {
    test('keyboard, validation and mocked submission at ' + width, async ({ page }) => {
      await page.setViewportSize({ width, height })
      const logs: string[] = []
      page.on('console', (m) => logs.push(m.text()))
      page.on('request', (r) => logs.push(r.url()))
      let count = 0
      let release!: () => void
      const gate = new Promise<void>((resolve) => {
        release = resolve
      })
      await page.route(endpoint, async (route) => {
        const request = route.request()
        count++
        expect(request.method()).toBe('POST')
        expect(request.headers().accept).toBe('application/json')
        const payload = request.postDataBuffer()!.toString()
        for (const value of [
          ...personal,
          'name="_gotcha"',
          'name="email"',
          'ScaleAhead AI | Design partnership or pilot',
        ])
          expect(payload.includes(value)).toBe(true)
        await gate
        await route.fulfill({ json: width === 390 ? { ok: true } : { next: '/thanks' } })
      })
      const section = page.locator('#contact')
      const shot = async (state: string) => {
        expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
        if (process.env.CONTACT_REVIEW)
          await section.screenshot({
            style: 'header { position: static !important; }',
            path: '../runs/contact-review/' + width + '-' + state + '.png',
          })
      }
      const send = page.getByRole('button', { name: 'Send inquiry' })
      await page.goto('./#contact')
      await shot('empty')
      await send.click()
      await expect(section.locator('[aria-invalid=true]')).toHaveCount(4)
      await expect(page.locator('#contact-name')).toBeFocused()
      await shot('errors')
      await page.keyboard.press('Tab')
      await page.keyboard.type('invalid')
      await send.click()
      await expect(section).toContainText('Enter a valid email')
      for (const [key, max] of Object.entries({ name: 100, email: 254, organization: 150, message: 3000 })) {
        const control = page.locator('#contact-' + key)
        await control.fill('a'.repeat(max + 1))
        expect((await control.inputValue()).length).toBe(max)
      }
      await page.goto('./?inquiry=pilot#contact')
      const select = page.locator('#contact-inquiry')
      await expect(select).toHaveValue('pilot')
      await shot('pilot')
      await page.locator('#contact-organization').press('Tab')
      await expect(select).toBeFocused()
      await select.selectOption('research')
      await expect(select).toHaveValue('research')
      await select.selectOption('pilot')
      await fill(page)
      expect(count).toBe(0)
      await send.press('Enter')
      await expect(section.locator('button')).toBeDisabled()
      await page.locator('#contact form').evaluate((form) => (form as HTMLFormElement).requestSubmit())
      await expect.poll(() => count).toBe(1)
      await shot('pending')
      release()
      await expect(section).toContainText('Thank you')
      await shot('success')
      expect(count).toBe(1)
      await page.getByText('Send another inquiry').click()
      await expect(page.locator('#contact-name')).toHaveValue('')
      await page.unroute(endpoint)
      await page.route(endpoint, (route) => route.fulfill({ status: 422, json: { error: 'Rejected' } }))
      await fill(page)
      await select.selectOption('media')
      await send.click()
      await expect(section.getByRole('alert')).toContainText('rejected')
      await shot('failed')
      expect(
        await page.evaluate(() => localStorage.length + sessionStorage.length + document.cookie.length),
      ).toBe(0)
      for (const value of personal)
        expect([...logs, page.url()].some((line) => decodeURIComponent(line).includes(value))).toBe(false)
    })
  }

  for (const [kind, status, message] of [
    ['rejection', 403, 'rejected'],
    ['rate', 429, 'wait'],
    ['quota', 429, 'allowance'],
    ['network', 0, 'network'],
    ['timeout', 0, 'timed out'],
    ['unexpected', 200, 'Unexpected'],
  ] as const) {
    test(kind + ' preserves all fields without retry', async ({ page }) => {
      if (kind === 'timeout') await page.clock.install()
      let count = 0
      await page.route(endpoint, async (route) => {
        count++
        if (kind === 'network') return route.abort()
        if (kind === 'timeout') return
        await route.fulfill({ status, json: kind === 'quota' ? { error: 'Monthly quota exceeded' } : {} })
      })
      await page.goto('./?inquiry=research#contact')
      await fill(page)
      await page.getByText('Send inquiry').click()
      await expect.poll(() => count).toBe(1)
      if (kind === 'timeout') await page.clock.fastForward(16000)
      await expect(page.locator('#contact [role=alert]')).toContainText(message)
      for (const [i, key] of ['name', 'email', 'organization', 'message'].entries())
        await expect(page.locator('#contact-' + key)).toHaveValue(personal[i])
      await expect(page.locator('#contact-inquiry')).toHaveValue('research')
      expect(count).toBe(1)
    })
  }
})
