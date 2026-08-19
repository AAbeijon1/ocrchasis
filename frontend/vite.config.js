import fs from 'node:fs'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// HTTPS solo si existen los certs (dev local). En build/producción no hacen falta.
const hasCerts = fs.existsSync('./certs/key.pem') && fs.existsSync('./certs/cert.pem')

export default defineConfig({
  // Base path para subpath (ej. /ocrchasis/ en prod). Dev usa "/"
  base: process.env.VITE_BASE_PATH || '/',
  plugins: [react()],
  server: {
    host: true,
    strictPort: true,
    ...(hasCerts
      ? {
          https: {
            key: fs.readFileSync('./certs/key.pem'),
            cert: fs.readFileSync('./certs/cert.pem'),
          },
        }
      : {}),
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8010',
        timeout: 1800000,
        proxyTimeout: 1800000,
        ws: true,
      },
      '/uploads': {
        target: 'http://127.0.0.1:8010',
        timeout: 1800000,
        proxyTimeout: 1800000,
      },
      '/outputs': {
        target: 'http://127.0.0.1:8010',
        timeout: 1800000,
        proxyTimeout: 1800000,
      },
    },
  },
})
