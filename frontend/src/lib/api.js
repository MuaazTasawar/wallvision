/** Empty in production: the API is on the same address as the dashboard. */
const API_BASE = (process.env.NEXT_PUBLIC_API_URL ?? '').replace(/\/$/, '')
const TIMEOUT_MS = 120_000

/** The scene and radar settings that a new visitor sees. Same as the API's defaults. */
export const DEFAULT_CONFIG = {
  bandwidth_ghz: 1.0,
  center_freq_ghz: 77.0,
  chirp_duration_us: 64.0,
  num_chirps: 128,
  num_samples: 256,
  sample_rate_mhz: 4.0,
  snr_db: 20.0,
  target_range_m: 4.0,
  target_velocity_mps: 0.0,
  breathing_rate_bpm: 15.0,
  breathing_amplitude_mm: 2.0,
  enable_heartbeat: true,
  heart_rate_bpm: 66.0,
  window_type: 'hann',
  cfar_guard_cells: 2,
  cfar_training_cells: 8,
  cfar_pfa: 0.000001,
}

/** `detail` is text for most errors and a list of fields for invalid input. */
export function describeError(status, body) {
  const detail = body?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail
      .map(({ loc = [], msg }) => {
        const field = loc.filter((part) => part !== 'body').join('.')
        return field ? `${field}: ${msg}` : msg
      })
      .join('; ')
  }
  if (status === 429) return 'Too many requests. Wait a moment and try again.'
  if (status === 413) return 'The file is too large.'
  if (status >= 502) return 'The radar backend is not available.'
  return `The request failed (${status}).`
}

async function request(path, options) {
  let response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...options,
      signal: AbortSignal.timeout(TIMEOUT_MS),
    })
  } catch (error) {
    throw new Error(
      error.name === 'TimeoutError'
        ? 'The radar backend took too long to answer.'
        : 'The radar backend cannot be reached.',
    )
  }
  const body = await response.json().catch(() => null)
  if (!response.ok) throw new Error(describeError(response.status, body))
  return body
}

export function getPipelineSteps() {
  return request('/api/pipeline-steps')
}

export function simulateFrame(config) {
  return request('/api/simulate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(config),
  })
}

export function uploadDataset(file, settings) {
  const form = new FormData()
  for (const [key, value] of Object.entries(settings)) form.append(key, String(value))
  form.append('file', file)
  return request('/api/upload-dataset', { method: 'POST', body: form })
}

export function getWebSocketUrl() {
  return `${(API_BASE || window.location.origin).replace(/^http/, 'ws')}/ws/radar-stream`
}
