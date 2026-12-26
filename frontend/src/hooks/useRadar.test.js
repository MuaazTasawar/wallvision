import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { useRadar } from './useRadar'

let sockets

class FakeSocket {
  static OPEN = 1
  readyState = 0
  sent = []
  constructor() { sockets.push(this) }
  send(text) { this.sent.push(JSON.parse(text)) }
  close() { this.readyState = 3 }
  open() { this.readyState = 1; this.onopen() }
  drop() { this.readyState = 3; this.onclose() }
  receive(message) { this.onmessage({ data: JSON.stringify(message) }) }
}

beforeEach(() => {
  sockets = []
  vi.useFakeTimers()
  vi.stubGlobal('WebSocket', FakeSocket)
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

const step = (index, data) => ({ type: 'step', index, data })

test('a live run collects the stages', () => {
  const { result } = renderHook(() => useRadar())
  act(() => sockets[0].open())
  act(() => result.current.runLive({ snr_db: 5 }))
  expect(sockets[0].sent).toEqual([{ snr_db: 5 }])
  expect(result.current.busy).toBe('live')

  act(() => {
    sockets[0].receive(step(0, { warnings: [] }))
    sockets[0].receive(step(1, { range_axis: [1] }))
  })
  expect(result.current.result).toEqual({ warnings: [], range_axis: [1] })
  expect(result.current.stagesDone).toBe(2)

  act(() => sockets[0].receive({ type: 'complete', summary: {} }))
  expect(result.current.busy).toBeNull()
})

test('a simulation replaces the result of an earlier live run', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({ range_axis: [2] })))
  const { result } = renderHook(() => useRadar())
  act(() => sockets[0].open())
  act(() => result.current.runLive({}))
  act(() => {
    sockets[0].receive(step(0, { range_axis: [1] }))
    sockets[0].receive({ type: 'complete' })
  })
  await act(() => result.current.runSimulation({}))
  expect(result.current.result).toEqual({ range_axis: [2] })
})

test('a lost connection ends the run and is restored', () => {
  const { result } = renderHook(() => useRadar())
  act(() => sockets[0].open())
  act(() => result.current.runLive({}))
  act(() => sockets[0].drop())
  expect(result.current).toMatchObject({ busy: null, connected: false })
  expect(result.current.error).toMatch('connection was lost')

  act(() => vi.advanceTimersByTime(1000))
  expect(sockets).toHaveLength(2)
  act(() => sockets[1].drop())
  act(() => vi.advanceTimersByTime(1999))
  expect(sockets).toHaveLength(2) // waits longer the second time
  act(() => vi.advanceTimersByTime(1))
  act(() => sockets[2].open())
  expect(result.current.connected).toBe(true)
})

test('nothing reconnects after leaving the page', () => {
  const { unmount } = renderHook(() => useRadar())
  unmount()
  sockets[0].onclose()
  vi.advanceTimersByTime(60_000)
  expect(sockets).toHaveLength(1)
})
