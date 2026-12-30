import { existsSync, readFileSync } from 'node:fs'
import { deployment } from '../deployment'
import { expect, test } from './safe-test'

test('deployment defaults and invalid settings', () => {
  expect(deployment({}).canonical).toBe('https://omiechoudhary.github.io/AgentLoadLab/')
  expect(deployment({ SITE_TARGET: 'cloudflare' }).url).toBe('https://scaleahead.ai/')
  for (const key of ['SITE_TARGET', 'SITE_CANONICAL_TARGET'])
    for (const value of ['', 'preview', 'https://example.org']) {
      expect(() => deployment({ [key]: value })).toThrow()
    }
})

test('metadata, crawler directives and static assets match the target', async ({ page, baseURL }) => {
  const site = deployment()
  await page.goto('./?inquiry=pilot#contact')
  await expect(page.locator('link[rel=canonical]')).toHaveAttribute('href', site.canonical)
  await expect(page.locator('meta[property="og:url"]')).toHaveAttribute('content', site.canonical)
  await expect(page.locator('meta[property="og:image"]')).toHaveAttribute('content', site.url + 'social-preview.png')
  await expect(page.locator('meta[name=robots]')).toHaveAttribute('content', site.indexable ? 'index,follow' : 'noindex,follow')
  for (const name of ['favicon.svg', 'favicon.png', 'apple-touch-icon.png']) {
    await expect(page.locator(`link[href="${site.base}${name}"]`)).toHaveCount(1)
  }
  for (const name of ['social-preview.png', 'apple-touch-icon.png', 'favicon.png', 'favicon.svg']) {
    const response = await page.request.get(baseURL + name)
    expect(response.headers()['content-type']).toMatch(/^image\//)
  }
  expect(readFileSync('dist/sitemap.xml', 'utf8')).toContain(`<loc>${site.canonical}</loc>`)
  expect(readFileSync('dist/robots.txt', 'utf8')).toContain('Sitemap: ' + site.canonical + 'sitemap.xml')
  expect(existsSync('dist/_headers')).toBe(site.host === 'cloudflare')
  if (site.host === 'cloudflare')
    expect(readFileSync('dist/_headers', 'utf8')).toContain('https://scaleahead-ai.pages.dev/*\n  X-Robots-Tag: noindex')
})
