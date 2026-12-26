'use client'

import { useState } from 'react'
import dynamic from 'next/dynamic'
import ChirpConfig from '@/components/ChirpConfig'
import DatasetUploader from '@/components/DatasetUploader'
import Messages from '@/components/Messages'
import PipelineSteps from '@/components/PipelineSteps'
import Sidebar from '@/components/Sidebar'
import TargetPanel from '@/components/TargetPanel'
import ThemeToggle from '@/components/ThemeToggle'
import { useRadar } from '@/hooks/useRadar'
import { useTheme } from '@/hooks/useTheme'
import { useView } from '@/hooks/useView'
import { DEFAULT_CONFIG } from '@/lib/api'

// Plotly needs a browser and is large, so it loads after the page.
const RangeDopplerMap = dynamic(() => import('@/components/RangeDopplerMap'), { ssr: false })
const MicroDopplerPlot = dynamic(() => import('@/components/MicroDopplerPlot'), { ssr: false })
const VitalSignsPanel = dynamic(() => import('@/components/VitalSignsPanel'), { ssr: false })

const TITLES = {
  dashboard: ['FMCW Radar Console', 'Human detection and vital signs from a simulated scene'],
  live: ['Live Pipeline', 'The six processing stages, streamed as they finish'],
  dataset: ['Dataset Upload', 'The same pipeline on a recorded radar capture'],
}

export default function Home() {
  const { theme, toggleTheme } = useTheme()
  const view = useView()
  const [config, setConfig] = useState(DEFAULT_CONFIG)
  const radar = useRadar()
  const { result, busy } = radar

  const scene = (
    <ChirpConfig
      config={config}
      onChange={(change) => setConfig((previous) => ({ ...previous, ...change }))}
      onRun={() => radar.runSimulation(config)}
      onRunLive={() => radar.runLive(config)}
      busy={busy}
      connected={radar.connected}
      liveFirst={view === 'live'}
    />
  )
  const [title, subtitle] = TITLES[view]

  return (
    <div className="lg:flex min-h-screen">
      <Sidebar active={view} />

      <main className="flex-1 min-w-0 px-4 lg:px-8 py-5 lg:py-6 max-w-[1300px] mx-auto w-full">
        <header className="flex items-center justify-between gap-3 mb-5">
          <div>
            <h1 className="text-xl font-bold">{title}</h1>
            <p className="dim text-[0.8rem] mt-0.5">{subtitle}</p>
          </div>
          <div className="flex items-center gap-3 shrink-0">
            <span className="pill" role="status">
              <span className={`dot ${radar.connected ? 'on' : 'busy'}`} />
              {radar.connected ? 'Connected' : 'Connecting'}
            </span>
            <ThemeToggle theme={theme} onToggle={toggleTheme} />
          </div>
        </header>

        <div className="grid grid-cols-12 gap-4">
          <div className="col-span-12 lg:col-span-4 xl:col-span-3 flex flex-col gap-4">
            {view === 'dataset' ? (
              <DatasetUploader onUpload={radar.runUpload} busy={busy} />
            ) : (
              scene
            )}
          </div>

          <div className="col-span-12 lg:col-span-8 xl:col-span-9 flex flex-col gap-4 min-w-0">
            <Messages error={radar.error} warnings={result?.warnings} />
            {view === 'live' && (
              <PipelineSteps done={radar.stagesDone} running={busy === 'live'} result={result} />
            )}
            <TargetPanel result={result} />
            <RangeDopplerMap result={result} theme={theme} />
            <MicroDopplerPlot result={result} theme={theme} />
            <VitalSignsPanel result={result} theme={theme} />
          </div>
        </div>
      </main>
    </div>
  )
}
