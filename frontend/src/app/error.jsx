'use client'

export default function ErrorPage({ reset }) {
  return (
    <main className="min-h-screen flex flex-col items-center justify-center gap-4 p-6 text-center">
      <h1 className="text-xl font-bold">Something went wrong</h1>
      <p className="dim text-sm">The console ran into an unexpected problem.</p>
      <button className="btn-primary" onClick={reset}>Try again</button>
    </main>
  )
}
