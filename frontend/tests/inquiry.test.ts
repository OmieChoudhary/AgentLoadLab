import { test } from 'node:test'
import assert from 'node:assert/strict'
import { approvedId, formEndpoint, inquiryFrom } from '../src/site/inquiry.ts'

test('only the approved public form is enabled', () => {
  for (const id of [undefined, '', 'YOUR_FORM_ID', 'xxxxxxxx', 'abcdefgh', approvedId + '/other'])
    assert.equal(formEndpoint(id), null)
  assert.equal(formEndpoint(approvedId), 'https://formspree.io/f/' + approvedId)
})

test('reject unknown and ambiguous topics', () => {
  for (const query of ['', '?inquiry=__proto__', '?inquiry=pilot&inquiry=media'])
    assert.equal(inquiryFrom(query), '')
})
