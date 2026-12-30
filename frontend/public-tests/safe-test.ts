import { test as base, expect } from '@playwright/test'

export { expect }
export const test = base.extend({
  context: async ({ context, baseURL }, use) => {
    let blocked = 0
    await context.route('**/*', (route) => {
      const request = route.request()
      if (request.url().startsWith(baseURL!) && request.method() === 'GET') return route.continue()
      blocked++
      return route.abort()
    })
    await use(context)
    expect(blocked, 'Unexpected external request or unmocked submission').toBe(0)
  },
})
