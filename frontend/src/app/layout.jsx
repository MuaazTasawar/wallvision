import localFont from 'next/font/local'
import { THEME_SCRIPT } from '@/hooks/useTheme'
import './globals.css'

const geist = localFont({ src: './fonts/GeistVF.woff', variable: '--font-geist', weight: '100 900' })

export const metadata = {
  title: 'WallVision: FMCW radar console',
  description: 'Radar signal processing from chirps to breathing and heart rate.',
}

export default function RootLayout({ children }) {
  return (
    <html lang="en" className={geist.variable} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body>{children}</body>
    </html>
  )
}
