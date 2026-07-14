import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8005',
        timeout: 1800000,
        proxyTimeout: 1800000,
      },
      '/uploads': {
        target: 'http://127.0.0.1:8005',
        timeout: 1800000,
        proxyTimeout: 1800000,
      },
      '/outputs': {
        target: 'http://127.0.0.1:8005',
        timeout: 1800000,
        proxyTimeout: 1800000,
      },
    },
  },
})
