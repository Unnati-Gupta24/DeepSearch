import './globals.css'
import type { Metadata } from 'next'

export const metadata: Metadata = {
  title: 'Market Research AI',
  description: 'AI-powered market research reports',
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  )
}
