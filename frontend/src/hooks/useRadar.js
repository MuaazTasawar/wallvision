'use client'

import { useCallback, useReducer } from 'react'
import { simulateFrame, uploadDataset } from '@/lib/api'
import { useRadarSocket } from './useRadarSocket'

const INITIAL = { busy: null, result: null, stagesDone: 0, error: null }

/**
 * One state for all three ways to run the pipeline, so that the screen always
 * shows the latest run. `busy` is null, 'simulate', 'upload' or 'live'.
 */
export function reducer(state, action) {
  switch (action.type) {
    case 'start':
      // The old picture stays until the new one is there, except in a live run.
      return {
        busy: action.mode,
        result: action.mode === 'live' ? null : state.result,
        stagesDone: action.mode === 'live' ? 0 : state.stagesDone,
        error: null,
      }
    case 'stage':
      if (state.busy !== 'live') return state
      return {
        ...state,
        result: { ...state.result, ...action.data },
        stagesDone: action.index + 1,
      }
    case 'result':
      return { busy: null, result: action.result, stagesDone: 6, error: null }
    case 'complete':
      return state.busy === 'live' ? { ...state, busy: null } : state
    case 'error':
      return { ...state, busy: null, error: action.message }
    case 'lost':
      return state.busy === 'live'
        ? { ...state, busy: null, error: 'The connection was lost during the run.' }
        : state
    default:
      return state
  }
}

export function useRadar() {
  const [state, dispatch] = useReducer(reducer, INITIAL)

  const onMessage = useCallback((message) => {
    if (message.type === 'step') {
      dispatch({ type: 'stage', index: message.index, data: message.data })
    } else if (message.type === 'complete') {
      dispatch({ type: 'complete' })
    } else if (message.type === 'error') {
      dispatch({ type: 'error', message: message.message })
    }
  }, [])
  const onLost = useCallback(() => dispatch({ type: 'lost' }), [])
  const { connected, send } = useRadarSocket({ onMessage, onLost })

  const run = useCallback(async (mode, job) => {
    dispatch({ type: 'start', mode })
    try {
      dispatch({ type: 'result', result: await job() })
    } catch (error) {
      dispatch({ type: 'error', message: error.message })
    }
  }, [])

  const runSimulation = useCallback(
    (config) => run('simulate', () => simulateFrame(config)),
    [run],
  )
  const runUpload = useCallback(
    (file, settings) => run('upload', () => uploadDataset(file, settings)),
    [run],
  )
  const runLive = useCallback(
    (config) => {
      dispatch({ type: 'start', mode: 'live' })
      if (!send(config)) dispatch({ type: 'error', message: 'There is no live connection.' })
    },
    [send],
  )

  return { ...state, connected, runSimulation, runUpload, runLive }
}
