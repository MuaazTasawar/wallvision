/** @type {import('next').NextConfig} */
const nextConfig = {
  // The dashboard needs no server of its own: `next build` writes plain files to out/.
  output: 'export',
  reactStrictMode: true,
  // Do not write AGENTS.md into the project on every `next dev`.
  agentRules: false,
  experimental: { agentUpgrade: false },
}

export default nextConfig
