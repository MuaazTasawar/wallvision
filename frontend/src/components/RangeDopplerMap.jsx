'use client'

import Plot, { ChartCard, chartColors } from './Plot'

const HEIGHT = 380
const COLORSCALES = {
  light: [[0, '#faf9f5'], [0.4, '#dde6da'], [0.7, '#8fb583'], [1, '#24491d']],
  dark: [[0, '#1a1a20'], [0.4, '#2c3a2c'], [0.7, '#4f7a45'], [1, '#a4e698']],
}

export default function RangeDopplerMap({ result, theme }) {
  const map = result?.range_doppler_db
  const { warn, text } = chartColors(theme)
  const card = {
    title: 'Range-Doppler map',
    subtitle: 'Reflected power by distance and velocity. Positive velocity means moving away.',
  }
  if (!map) {
    return <ChartCard {...card} height={120} placeholder="Run a simulation to see the map." />
  }

  const detections = result.detections ?? []
  return (
    <ChartCard {...card}>
      <Plot
        theme={theme}
        height={HEIGHT}
        label={`Range-Doppler map with ${detections.length} marked targets`}
        xaxis={{ title: 'Range (m)', range: [0, result.range_axis.at(-1)] }}
        yaxis={{
          title: 'Velocity (m/s)',
          range: [result.velocity_axis[0], result.velocity_axis.at(-1)],
        }}
        data={[
          {
            type: 'heatmap',
            z: map, x: result.range_axis, y: result.velocity_axis,
            zmin: -70, zmax: 0,
            colorscale: COLORSCALES[theme],
            colorbar: {
              title: { text: 'dB', font: { size: 11 } },
              tickfont: { color: text, size: 10 }, outlinewidth: 0, thickness: 12,
            },
            hovertemplate: '%{x:.2f} m<br>%{y:.2f} m/s<br>%{z:.1f} dB<extra></extra>',
          },
          {
            type: 'scatter', mode: 'markers+text', showlegend: false,
            x: detections.map((d) => d.range_m),
            y: detections.map((d) => d.velocity_mps),
            marker: { size: 16, color: 'transparent', line: { color: warn, width: 2 } },
            text: detections.map((_, i) => `T${i + 1}`),
            textposition: 'top center',
            textfont: { color: warn, size: 12, weight: 600 },
            customdata: detections.map((d) => d.snr_db),
            hovertemplate:
              '%{text}<br>%{x:.2f} m<br>%{y:.2f} m/s<br>SNR %{customdata:.1f} dB<extra></extra>',
          },
        ]}
      />
    </ChartCard>
  )
}
