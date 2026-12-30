import { test as base, expect } from '@playwright/test'

export { expect }
export const test = base.extend({
  context: async ({ context, baseURL }, use) => {
    let blocked = 0
    await context.route('**/*', (route) => {
      const request = route.request()
      // WebKit probes local blob URLs when starting the captioned video.
      const localBlob = request.url().startsWith('blob:' + new URL(baseURL!).origin + '/')
      if (request.method() === 'GET' && (request.url().startsWith(baseURL!) || localBlob))
        return route.continue()
      blocked++
      return route.abort()
    })
    await use(context)
    expect(blocked, 'Unexpected external request or unmocked submission').toBe(0)
  },
})
