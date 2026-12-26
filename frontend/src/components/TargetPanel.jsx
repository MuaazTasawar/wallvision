import { explainStatus } from '@/lib/vitals'

const MAX_SHOWN = 8

function Rate({ value, label, color }) {
  return (
    <div>
      <div className="text-3xl font-bold" style={{ color }}>
        {value === null ? '–' : value.toFixed(1)}
      </div>
      <div className="dim text-[0.72rem] mt-1">{label}</div>
    </div>
  )
}

function VitalSigns({ result }) {
  if (result.vital_signs_status === undefined) return <p className="dim text-[0.82rem]">Measuring…</p>
  if (!result.vital_signs_detected) {
    return <p className="dim text-[0.82rem]">{explainStatus(result.vital_signs_status)}</p>
  }
  return (
    <>
      <div className="grid grid-cols-2 gap-4">
        <Rate value={result.breathing_rate_bpm} label="Breathing (BPM)" color="var(--good)" />
        <Rate value={result.heart_rate_bpm} label="Heart rate (BPM)" color="var(--warn)" />
      </div>
      {result.heart_rate_bpm === null && (
        <p className="dim text-[0.75rem] mt-3">No heartbeat stands out from the noise.</p>
      )}
    </>
  )
}

export default function TargetPanel({ result }) {
  const detections = result?.detections
  return (
    <div className="grid md:grid-cols-2 gap-4">
      <section className="card" aria-labelledby="targets-title">
        <h2 id="targets-title" className="card-title">Targets</h2>
        <p className="card-subtitle">Cells above the CFAR threshold, strongest first</p>
        {!detections && <p className="dim text-[0.82rem]">Nothing measured yet.</p>}
        {detections?.length === 0 && <p className="dim text-[0.82rem]">No target detected.</p>}
        {detections?.length > 0 && (
          <ul className="flex flex-col gap-2">
            {detections.slice(0, MAX_SHOWN).map((d, i) => (
              <li key={`${d.range_bin}-${d.doppler_bin}`} className="target">
                <span className="flex items-center gap-2.5">
                  <span className="pill active">T{i + 1}</span>
                  <span className="font-medium">{d.range_m.toFixed(2)} m</span>
                </span>
                <span className="dim flex items-center gap-3 text-[0.78rem]">
                  {d.velocity_mps.toFixed(2)} m/s
                  <span className="pill good">{d.snr_db.toFixed(1)} dB</span>
                </span>
              </li>
            ))}
            {detections.length > MAX_SHOWN && (
              <li className="dim text-[0.78rem]">and {detections.length - MAX_SHOWN} more</li>
            )}
          </ul>
        )}
      </section>

      <section className="card" aria-labelledby="vitals-title">
        <h2 id="vitals-title" className="card-title">Vital signs</h2>
        <p className="card-subtitle">Measured from the phase of the strongest target</p>
        {result ? <VitalSigns result={result} /> : <p className="dim text-[0.82rem]">Nothing measured yet.</p>}
      </section>
    </div>
  )
}
