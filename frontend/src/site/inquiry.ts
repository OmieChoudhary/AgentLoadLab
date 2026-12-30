export const approvedId = 'mjyrzvlr'

export function formEndpoint(id?: string) {
  return id === approvedId ? `https://formspree.io/f/${approvedId}` : null
}

export const topics = new Map([
  ['capacity', 'Performance and capacity planning'],
  ['regression', 'Performance regression testing'],
  ['infrastructure', 'Infrastructure simulation'],
  ['pilot', 'Design partnership or pilot'],
  ['research', 'Research collaboration'],
  ['media', 'Podcast or media inquiry'],
  ['speaking', 'Speaking opportunity'],
  ['investment', 'Investment or strategic partnership'],
  ['open-source', 'Open-source contribution'],
  ['other', 'Something else'],
])

export function inquiryFrom(search: string) {
  const values = new URLSearchParams(search).getAll('inquiry')
  return values.length === 1 && topics.has(values[0]) ? values[0] : ''
}

export async function sendInquiry(endpoint: string, data: FormData): Promise<string | null> {
  const topic = topics.get(String(data.get('inquiry')))
  if (!topic || data.get('_gotcha')) return 'Please check your form details before sending.'
  data.set('inquiry', topic)
  data.set('subject', 'ScaleAhead AI | ' + topic)

  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), 15000)
  try {
    const response = await fetch(endpoint, {
      method: 'POST',
      body: data,
      headers: { Accept: 'application/json' },
      redirect: 'error',
      referrerPolicy: 'origin',
      signal: controller.signal,
    })
    const result = await response.json().catch(() => null)
    if (controller.signal.aborted) throw Error()
    const reason = JSON.stringify(result?.errors ?? result?.error ?? result?.message ?? '')
    if (response.status === 402 || /quota|allowance|monthly|submission limit/i.test(reason)) {
      return 'This form has reached its submission allowance. Please try again later.'
    }
    if (response.status === 429) return 'Too many inquiries. Please wait before trying again.'
    if (!response.ok || result?.ok === false || result?.errors?.length || result?.error) {
      return 'Formspree rejected this inquiry. Check your details or try again later.'
    }
    // Formspree's client recognizes a next string. Stay on this page.
    if (result?.ok !== true && !(typeof result?.next === 'string' && result.next.trim()))
      return 'Unexpected response. Submission could not be confirmed.'
    return null
  } catch {
    return controller.signal.aborted
      ? 'Request timed out. Submission could not be confirmed.'
      : 'Connection lost. Submission could not be confirmed. Check your network.'
  } finally {
    clearTimeout(timer)
  }
}
