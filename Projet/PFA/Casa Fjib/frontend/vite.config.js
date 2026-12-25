import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// The launcher can move the backend to another port and passes PFA_API_URL.
const apiTarget = process.env.PFA_API_URL || 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': apiTarget
    }
  },
  preview: {
    proxy: {
      '/api': apiTarget
    }
  }
})
