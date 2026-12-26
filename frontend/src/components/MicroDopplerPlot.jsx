'use client'

import Plot, { ChartCard, chartColors } from './Plot'

const HEIGHT = 300
const COLORSCALES = {
  light: [[0, '#faf9f5'], [0.4, '#d6e0e3'], [0.7, '#7fa3b3'], [1, '#1f4a5c']],
  dark: [[0, '#1a1a20'], [0.4, '#2e3d44'], [0.7, '#3d6b7a'], [1, '#a5dcef']],
}

export default function MicroDopplerPlot({ result, theme }) {
  const card = {
    title: 'Micro-Doppler spectrogram',
    subtitle: 'Wavelet transform of the chest motion. Dashed lines are the measured rates.',
  }
  if (!result?.cwt_power_db) {
    return <ChartCard {...card} height={80} placeholder="Appears for a person at rest." />
  }

  const { text, good, warn } = chartColors(theme)
  const background = theme === 'dark' ? 'rgba(31,31,38,0.85)' : 'rgba(255,255,255,0.85)'
  const rates = [
    ['Breathing', result.breathing_rate_bpm, good],
    ['Heart', result.heart_rate_bpm, warn],
  ].filter(([, bpm]) => bpm != null)

  return (
    <ChartCard {...card}>
      <Plot
        theme={theme}
        height={HEIGHT}
        label="Strength of chest motion by frequency over time"
        xaxis={{ title: 'Time (s)', showgrid: false }}
        yaxis={{
          title: 'Rate (BPM)', type: 'log', showgrid: false,
          tickvals: [5, 10, 20, 40, 80, 160],
        }}
        // A pale line below each dashed one keeps it visible on any colour.
        shapes={rates.flatMap(([, bpm, color]) => {
          const line = { type: 'line', xref: 'paper', x0: 0, x1: 1, y0: bpm, y1: bpm }
          return [
            { ...line, line: { color: background, width: 4 } },
            { ...line, line: { color, width: 2, dash: 'dash' } },
          ]
        })}
        annotations={rates.map(([name, bpm, color]) => ({
          xref: 'paper', x: 0.99, xanchor: 'right', y: Math.log10(bpm), yanchor: 'bottom',
          text: `<b>${name} ${bpm.toFixed(1)}</b>`, font: { color, size: 12 }, showarrow: false,
          bgcolor: background,
        }))}
        data={[{
          type: 'heatmap',
          z: result.cwt_power_db, x: result.cwt_time_axis, y: result.cwt_frequency_axis,
          colorscale: COLORSCALES[theme],
          colorbar: {
            title: { text: 'dB', font: { size: 11 } },
            tickfont: { color: text, size: 10 }, outlinewidth: 0, thickness: 12,
          },
          hovertemplate: '%{x:.1f} s<br>%{y:.0f} BPM<br>%{z:.1f} dB<extra></extra>',
        }]}
      />
    </ChartCard>
  )
}
