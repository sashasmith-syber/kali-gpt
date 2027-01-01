import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

declare const process: { env: Record<string, string | undefined> }

// Specific cloud preview domains only — never `allowedHosts: true`, which would
// disable Vite's DNS-rebinding protection.
const CLOUD_PREVIEW_HOSTS = [
  '.vercel.run',
  '.v0.app',
  '.v0.dev',
  '.v0.build',
  '.vercel.app',
  'localhost',
  '127.0.0.1',
]

const envAllowedHosts = (process.env.VITE_ALLOWED_HOSTS ?? '')
  .split(',')
  .map((host) => host.trim())
  .filter(Boolean)

const allowedHosts = Array.from(
  new Set([...CLOUD_PREVIEW_HOSTS, ...envAllowedHosts])
)

export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    port: Number(process.env.PORT) || 5173,
    strictPort: false,
    allowedHosts,
  },
  preview: {
    host: '0.0.0.0',
    port: Number(process.env.PORT) || 4173,
    strictPort: false,
    allowedHosts,
  },
})
