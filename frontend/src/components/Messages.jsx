export default function Messages({ error, warnings = [] }) {
  if (!error && warnings.length === 0) return null
  return (
    <div className="flex flex-col gap-2">
      {error && <p role="alert" className="message bad">{error}</p>}
      {warnings.map((warning) => (
        <p key={warning} role="status" className="message warn">{warning}</p>
      ))}
    </div>
  )
}
