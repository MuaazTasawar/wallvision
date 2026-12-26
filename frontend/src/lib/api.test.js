import { afterEach, expect, test, vi } from 'vitest'
import { describeError, getWebSocketUrl, simulateFrame, uploadDataset } from './api'

afterEach(() => vi.unstubAllGlobals())

test('describes text, field and unknown errors', () => {
  expect(describeError(400, { detail: 'File too small' })).toBe('File too small')
  expect(
    describeError(422, { detail: [{ loc: ['body', 'snr_db'], msg: 'too big' }, { loc: ['body'], msg: 'no' }] }),
  ).toBe('snr_db: too big; no')
  expect(describeError(502, null)).toBe('The radar backend is not available.')
  expect(describeError(418, null)).toBe('The request failed (418).')
})

test('an unreachable backend gives a readable error', async () => {
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
  await expect(simulateFrame({})).rejects.toThrow('cannot be reached')
})

test('an upload sends the file and every setting', async () => {
  const fetch = vi.fn().mockResolvedValue(Response.json({ ok: true }))
  vi.stubGlobal('fetch', fetch)
  await uploadDataset(new File(['x'], 'a.bin'), { num_chirps: 16, iq_order: 'iiqq' })
  const form = fetch.mock.calls[0][1].body
  expect(form.get('num_chirps')).toBe('16')
  expect(form.get('iq_order')).toBe('iiqq')
  expect(form.get('file').name).toBe('a.bin')
})

test('the socket uses the address of the page', () => {
  expect(getWebSocketUrl()).toBe(`${window.location.origin.replace('http', 'ws')}/ws/radar-stream`)
})
