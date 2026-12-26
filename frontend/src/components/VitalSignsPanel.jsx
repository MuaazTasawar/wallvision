'use client'

import Plot, { ChartCard, chartColors } from './Plot'

export default function VitalSignsPanel({ result, theme }) {
  const card = {
    title: 'Chest motion',
    subtitle: 'Phase of the target, and the part of it in the breathing band',
  }
  const phase = result?.phase_signal
  if (!phase) {
    return <ChartCard {...card} height={80} placeholder="Appears for a person at rest." />
  }

  const { faint, good } = chartColors(theme)
  const seconds = phase.map((_, i) => i / result.phase_rate_hz)
  const line = (name, y, color, width) => ({
    type: 'scatter', mode: 'lines', name, x: seconds, y, line: { color, width },
    hovertemplate: '%{y:.2f} rad<extra></extra>',
  })
  return (
    <ChartCard {...card}>
      <Plot
        theme={theme}
        height={240}
        label="Measured phase and breathing signal over time"
        xaxis={{ title: 'Time (s)' }}
        yaxis={{ title: 'Phase (rad)' }}
        legend={{ orientation: 'h', y: 1.15 }}
        data={[
          line('Measured phase', phase, faint, 1.5),
          line('Breathing band', result.breathing_signal, good, 2),
        ]}
      />
    </ChartCard>
  )
}
