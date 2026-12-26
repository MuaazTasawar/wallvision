import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { DEFAULT_CONFIG } from '@/lib/api'
import ChirpConfig from './ChirpConfig'
import DatasetUploader from './DatasetUploader'
import TargetPanel from './TargetPanel'

afterEach(cleanup)

const target = { range_bin: 1, doppler_bin: 2, range_m: 4, velocity_mps: 0, snr_db: 50 }

test('vital signs are shown when they were measured', () => {
  render(<TargetPanel result={{
    detections: [target], vital_signs_status: 'ok', vital_signs_detected: true,
    breathing_rate_bpm: 15, heart_rate_bpm: null,
  }} />)
  expect(screen.getByText('15.0')).toBeTruthy()
  expect(screen.getByText(/No heartbeat stands out/)).toBeTruthy()
})

test('missing vital signs are explained', () => {
  render(<TargetPanel result={{
    detections: [target], vital_signs_status: 'capture_too_short', vital_signs_detected: false,
  }} />)
  expect(screen.getByText(/at least 10 seconds/i)).toBeTruthy()
})

test('scene sliders have names and report numbers', () => {
  const onChange = vi.fn()
  render(<ChirpConfig config={DEFAULT_CONFIG} onChange={onChange} busy={null} connected />)
  fireEvent.change(screen.getByLabelText(/Target range/), { target: { value: '7.5' } })
  expect(onChange).toHaveBeenCalledWith({ target_range_m: 7.5 })
})

test('running is blocked while busy or offline', () => {
  const { rerender } = render(
    <ChirpConfig config={DEFAULT_CONFIG} busy={null} connected={false} />,
  )
  expect(screen.getByText('Run live pipeline').disabled).toBe(true)
  expect(screen.getByText('Run simulation').disabled).toBe(false)
  rerender(<ChirpConfig config={DEFAULT_CONFIG} busy="simulate" connected />)
  expect(screen.getByText('Processing…').disabled).toBe(true)
})

test('an upload passes the file and the capture shape', () => {
  const onUpload = vi.fn()
  render(<DatasetUploader onUpload={onUpload} busy={null} />)
  const file = new File(['x'], 'capture.bin')
  fireEvent.change(screen.getByLabelText('Capture file'), { target: { files: [file] } })
  fireEvent.change(screen.getByLabelText('Chirps per frame'), { target: { value: '64' } })
  fireEvent.click(screen.getByText('Process capture'))
  expect(onUpload).toHaveBeenCalledWith(file, expect.objectContaining({ num_chirps: '64', num_samples: 256 }))
})
