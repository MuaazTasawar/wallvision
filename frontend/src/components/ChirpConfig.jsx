const SCENE = [
  { key: 'target_range_m', label: 'Target range', unit: 'm', min: 0.5, max: 20, step: 0.1 },
  { key: 'target_velocity_mps', label: 'Velocity', unit: 'm/s', min: -5, max: 5, step: 0.1 },
  { key: 'breathing_rate_bpm', label: 'Breathing rate', unit: 'BPM', min: 5, max: 40, step: 1 },
  { key: 'breathing_amplitude_mm', label: 'Chest motion', unit: 'mm', min: 0.1, max: 10, step: 0.1 },
  { key: 'heart_rate_bpm', label: 'Heart rate', unit: 'BPM', min: 50, max: 130, step: 1 },
]

const RADAR = [
  { key: 'bandwidth_ghz', label: 'Bandwidth', unit: 'GHz', min: 0.1, max: 4, step: 0.1 },
  { key: 'center_freq_ghz', label: 'Centre frequency', unit: 'GHz', min: 24, max: 81, step: 1 },
  { key: 'snr_db', label: 'SNR', unit: 'dB', min: 0, max: 50, step: 1 },
]

const WINDOWS = [['hann', 'Hann'], ['blackman', 'Blackman'], ['rectangular', 'Rectangular']]
const FALSE_ALARM_RATES = [
  [0.01, '1 in 100'],
  [0.0001, '1 in 10,000'],
  [0.000001, '1 in 1 million'],
  [0.00000001, '1 in 100 million'],
]

function Slider({ field, value, onChange, disabled }) {
  return (
    <label className="block">
      <span className="flex justify-between items-baseline mb-1.5 text-[0.78rem]">
        <span className="dim">{field.label}</span>
        <span className="font-semibold">{value} {field.unit}</span>
      </span>
      <input
        type="range"
        min={field.min} max={field.max} step={field.step}
        value={value}
        disabled={disabled}
        aria-valuetext={`${value} ${field.unit}`}
        onChange={(e) => onChange({ [field.key]: Number(e.target.value) })}
      />
    </label>
  )
}

function Select({ label, value, options, onChange }) {
  return (
    <label className="block text-[0.78rem]">
      <span className="dim block mb-1">{label}</span>
      <select className="text-input" value={value} onChange={(e) => onChange(e.target.value)}>
        {options.map(([key, text]) => <option key={key} value={key}>{text}</option>)}
      </select>
    </label>
  )
}

export default function ChirpConfig({
  config, onChange, onRun, onRunLive, busy, connected, liveFirst,
}) {
  const slider = (field) => (
    <Slider
      key={field.key} field={field} value={config[field.key]} onChange={onChange}
      disabled={field.key === 'heart_rate_bpm' && !config.enable_heartbeat}
    />
  )
  const simulate = (
    <button
      key="simulate" disabled={busy !== null} onClick={onRun}
      className={`${liveFirst ? 'btn-secondary' : 'btn-primary'} w-full`}
    >
      {busy === 'simulate' ? 'Processing…' : 'Run simulation'}
    </button>
  )
  const live = (
    <button
      key="live" disabled={busy !== null || !connected} onClick={onRunLive}
      className={`${liveFirst ? 'btn-primary' : 'btn-secondary'} w-full`}
    >
      {busy === 'live' ? 'Streaming…' : 'Run live pipeline'}
    </button>
  )

  return (
    <section className="card" aria-labelledby="scene-title">
      <h2 id="scene-title" className="card-title">Scene</h2>
      <p className="card-subtitle">The simulated person and radar</p>

      <div className="flex flex-col gap-4">
        {SCENE.map(slider)}
        <label className="dim flex items-center gap-2 text-[0.78rem] cursor-pointer select-none">
          <input
            type="checkbox"
            checked={config.enable_heartbeat}
            onChange={(e) => onChange({ enable_heartbeat: e.target.checked })}
          />
          Simulate a heartbeat
        </label>
        <hr />
        {RADAR.map(slider)}
        <details className="text-[0.78rem]">
          <summary className="dim cursor-pointer select-none">Processing</summary>
          <div className="flex flex-col gap-3 mt-3">
            <Select
              label="FFT window" options={WINDOWS} value={config.window_type}
              onChange={(value) => onChange({ window_type: value })}
            />
            <Select
              label="False alarms per cell" options={FALSE_ALARM_RATES} value={config.cfar_pfa}
              onChange={(value) => onChange({ cfar_pfa: Number(value) })}
            />
          </div>
        </details>
      </div>

      <div className="flex flex-col gap-2 mt-5 pt-5 border-t">
        {liveFirst ? [live, simulate] : [simulate, live]}
      </div>
    </section>
  )
}
