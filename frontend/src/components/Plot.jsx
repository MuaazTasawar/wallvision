'use client'

import Plotly from 'plotly.js-cartesian-dist-min'
import createPlotlyComponent from 'react-plotly.js/factory'

const PlotlyChart = createPlotlyComponent(Plotly)

const COLORS = {
  light: { grid: '#e8e5dc', text: '#5f5f5a', good: '#3d6b35', warn: '#a3611c', faint: '#bdb7a6' },
  dark: { grid: '#2c2c34', text: '#a0a0a8', good: '#6fb863', warn: '#d99a4e', faint: '#565b64' },
}
export const chartColors = (theme) => COLORS[theme]

/** A Plotly chart in the style of the console, with a text alternative. */
export default function Plot({ data, xaxis, yaxis, height, theme, label, ...layout }) {
  const { grid, text } = COLORS[theme]
  // Plotly measures text outside the page, where 'inherit' would mean another font.
  const family = getComputedStyle(document.body).fontFamily
  const axis = ({ title, ...rest }) => ({
    title: { text: title, font: { size: 11 }, standoff: 8 },
    gridcolor: grid,
    zeroline: false,
    tickfont: { size: 10 },
    ...rest,
  })
  return (
    <div role="img" aria-label={label}>
      <PlotlyChart
        data={data}
        layout={{
          autosize: true,
          height,
          margin: { l: 55, r: 15, t: 10, b: 50 },
          paper_bgcolor: 'transparent',
          plot_bgcolor: 'transparent',
          font: { family, color: text },
          xaxis: axis(xaxis),
          yaxis: axis(yaxis),
          ...layout,
        }}
        config={{ displayModeBar: false, responsive: true }}
        style={{ width: '100%' }}
        useResizeHandler
      />
    </div>
  )
}

export function ChartCard({ title, subtitle, height, placeholder, children }) {
  return (
    <section className="card">
      <h2 className="card-title">{title}</h2>
      <p className="card-subtitle">{subtitle}</p>
      {placeholder ? (
        <p className="dim flex items-center justify-center text-center text-[0.85rem]" style={{ height }}>
          {placeholder}
        </p>
      ) : children}
    </section>
  )
}
