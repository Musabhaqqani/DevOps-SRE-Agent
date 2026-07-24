import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: {
      // String shorthand: forward /api requests to your Node backend
      // VITE_NODE_BACKEND_URL overrides the default for docker-compose, where
      // the dev server runs inside the frontend container and "localhost"
      // would otherwise resolve to that container instead of node-backend.
      '/api': {
        target: process.env.VITE_NODE_BACKEND_URL || 'http://localhost:8000',
        changeOrigin: true,
        secure: false,
      },
      // Forward agents-service routes to the agents-service backend
      // VITE_AGENTS_API_URL overrides the default for docker-compose (see above).
      '/incidents': {
        target: process.env.VITE_AGENTS_API_URL || 'http://localhost:9000',
        changeOrigin: true,
        secure: false,
      },
      '/pull-requests': {
        target: process.env.VITE_AGENTS_API_URL || 'http://localhost:9000',
        changeOrigin: true,
        secure: false,
      },
      '/deployments': {
        target: process.env.VITE_AGENTS_API_URL || 'http://localhost:9000',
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