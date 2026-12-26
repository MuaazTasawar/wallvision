'use client'

import { useState } from 'react'

const FIELDS = [
  { key: 'num_chirps', label: 'Chirps per frame', min: 16, max: 512, step: 1 },
  { key: 'num_samples', label: 'Samples per chirp', min: 64, max: 1024, step: 1 },
  { key: 'frame_rate_hz', label: 'Frames per second', min: 1, max: 200, step: 'any' },
  { key: 'sample_rate_mhz', label: 'ADC rate (MHz)', min: 1, max: 20, step: 'any' },
  { key: 'bandwidth_ghz', label: 'Bandwidth (GHz)', min: 0.1, max: 4, step: 'any' },
  { key: 'center_freq_ghz', label: 'Centre (GHz)', min: 24, max: 81, step: 'any' },
  { key: 'chirp_duration_us', label: 'Chirp time (µs)', min: 10, max: 500, step: 'any' },
]

const DEFAULTS = {
  num_chirps: 128,
  num_samples: 256,
  frame_rate_hz: 20,
  sample_rate_mhz: 4,
  bandwidth_ghz: 1,
  center_freq_ghz: 77,
  chirp_duration_us: 64,
  iq_order: 'iq',
}
/** What backend/tools/make_capture.py writes. */
const SAMPLE = { ...DEFAULTS, num_chirps: 16, num_samples: 64, sample_rate_mhz: 1 }

export default function DatasetUploader({ onUpload, busy }) {
  const [file, setFile] = useState(null)
  const [settings, setSettings] = useState(DEFAULTS)
  const [dragOver, setDragOver] = useState(false)

  const change = (key, value) => setSettings((previous) => ({ ...previous, [key]: value }))

  return (
    <form
      className="card"
      onSubmit={(e) => {
        e.preventDefault()
        if (file) onUpload(file, settings)
      }}
    >
      <h2 className="card-title">Radar capture</h2>
      <p className="card-subtitle">Raw .bin file of a TI DCA1000 board, one receive channel</p>

      <label
        className={`dropzone ${dragOver ? 'over' : ''}`}
        onDragOver={(e) => { e.preventDefault(); setDragOver(true) }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => {
          e.preventDefault()
          setDragOver(false)
          if (e.dataTransfer.files[0]) setFile(e.dataTransfer.files[0])
        }}
      >
        <input
          type="file" accept=".bin" className="sr-only"
          aria-label="Capture file"
          onChange={(e) => setFile(e.target.files[0] ?? null)}
        />
        {file ? (
          <>
            <span className="font-semibold break-all">{file.name}</span>
            <span className="dim block mt-1">{(file.size / 2 ** 20).toFixed(1)} MB</span>
          </>
        ) : 'Drop a .bin file here, or click to choose one'}
      </label>

      <p className="dim text-[0.75rem] mt-4 mb-2">
        The file does not say how it was recorded, so these have to match your board.{' '}
        <button type="button" className="underline" onClick={() => setSettings(SAMPLE)}>
          Use the sample capture settings
        </button>
      </p>
      <div className="grid grid-cols-2 gap-3">
        {FIELDS.map(({ key, label, ...limits }) => (
          <label key={key} className="text-[0.72rem]">
            <span className="dim block mb-1">{label}</span>
            <input
              type="number" required className="text-input" value={settings[key]} {...limits}
              onChange={(e) => change(key, e.target.value)}
            />
          </label>
        ))}
        <label className="text-[0.72rem]">
          <span className="dim block mb-1">Sample order</span>
          <select
            className="text-input" value={settings.iq_order}
            onChange={(e) => change('iq_order', e.target.value)}
          >
            <option value="iq">I Q I Q</option>
            <option value="iiqq">I I Q Q</option>
          </select>
        </label>
      </div>

      <button className="btn-primary w-full mt-4" disabled={!file || busy !== null}>
        {busy === 'upload' ? 'Processing…' : 'Process capture'}
      </button>
    </form>
  )
}
