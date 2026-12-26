'use client'

import { useEffect, useState } from 'react'
import { getPipelineSteps } from '@/lib/api'
import { explainStatus } from '@/lib/vitals'

const NAMES = [
  'Chirp Generation', 'Range FFT', 'Doppler FFT',
  'OS-CFAR Detection', 'Micro-Doppler CWT', 'Vital Sign Extraction',
]

function summarize(result) {
  const count = result.detections.length
  if (count === 0) return 'No target detected.'
  const found = `${count} target${count === 1 ? '' : 's'} detected.`
  return result.vital_signs_detected
    ? `${found} Breathing at ${result.breathing_rate_bpm} BPM.`
    : `${found} ${explainStatus(result.vital_signs_status)}`
}

export default function PipelineSteps({ done, running, result }) {
  const [details, setDetails] = useState([])

  useEffect(() => {
    let active = true
    getPipelineSteps()
      .then(({ steps }) => active && setDetails(steps))
      .catch(() => {}) // The names are enough to follow a run.
    return () => { active = false }
  }, [])

  return (
    <section className="card" aria-labelledby="steps-title">
      <h2 id="steps-title" className="card-title">Pipeline stages</h2>
      <p className="card-subtitle" aria-live="polite">
        {running && `Stage ${Math.min(done + 1, 6)} of 6`}
        {!running && done === 6 && result ? summarize(result) : null}
        {!running && done < 6 && 'Run the live pipeline to follow each stage.'}
      </p>
      <ol className="grid sm:grid-cols-2 xl:grid-cols-3 gap-2">
        {NAMES.map((name, index) => {
          const finished = index < done
          const state = finished ? 'on' : running && index === done ? 'busy' : 'off'
          return (
            <li key={name} className={`stage ${finished ? 'done' : ''}`}>
              <div className="flex items-center gap-2 text-[0.82rem] font-semibold">
                <span className={`dot ${state}`} />
                {index + 1}. {name}
                {finished && <span className="sr-only">(done)</span>}
              </div>
              {details[index] && (
                <>
                  <p className="dim text-[0.75rem] mt-1.5">{details[index].description}</p>
                  <p className="formula">{details[index].formula}</p>
                </>
              )}
            </li>
          )
        })}
      </ol>
    </section>
  )
}
