import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: {
      // String shorthand: forward /api requests to your Node backend
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
        secure: false,
      },
      // Forward agents-service routes to the agents-service backend
      '/incidents': {
        target: 'http://localhost:9000',
        changeOrigin: true,
        secure: false,
      },
      '/pull-requests': {
        target: 'http://localhost:9000',
        changeOrigin: true,
        secure: false,
      },
      '/deployments': {
        target: 'http://localhost:9000',
        changeOrigin: true,
        secure: false,
      },
      '/dev': {
        target: 'http://localhost:9000',
        changeOrigin: true,
        secure: false,
      }
    }
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/setupTests.js'],
  },
})