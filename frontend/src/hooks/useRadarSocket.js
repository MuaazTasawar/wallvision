'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { getWebSocketUrl } from '@/lib/api'

const FIRST_RETRY_MS = 1000
const MAX_RETRY_MS = 15_000

/**
 * A WebSocket that reconnects on its own, waiting longer after every failure.
 * `onMessage` gets parsed messages, `onLost` is called when an open connection ends.
 */
export function useRadarSocket({ onMessage, onLost }) {
  const [connected, setConnected] = useState(false)
  const socketRef = useRef(null)
  const handlers = useRef({ onMessage, onLost })

  useEffect(() => {
    handlers.current = { onMessage, onLost }
  }, [onMessage, onLost])

  useEffect(() => {
    let stopped = false
    let retryMs = FIRST_RETRY_MS
    let timer

    const connect = () => {
      const socket = new WebSocket(getWebSocketUrl())
      let opened = false
      socketRef.current = socket
      socket.onopen = () => {
        if (stopped) return
        opened = true
        retryMs = FIRST_RETRY_MS
        setConnected(true)
      }
      socket.onmessage = (event) => {
        if (!stopped) handlers.current.onMessage(JSON.parse(event.data))
      }
      socket.onclose = () => {
        if (stopped) return
        setConnected(false)
        if (opened) handlers.current.onLost()
        timer = setTimeout(connect, retryMs)
        retryMs = Math.min(retryMs * 2, MAX_RETRY_MS)
      }
    }
    connect()

    return () => {
      stopped = true
      clearTimeout(timer)
      socketRef.current?.close()
    }
  }, [])

  const send = useCallback((message) => {
    if (socketRef.current?.readyState !== WebSocket.OPEN) return false
    socketRef.current.send(JSON.stringify(message))
    return true
  }, [])

  return { connected, send }
}
