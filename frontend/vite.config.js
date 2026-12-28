import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
const apiTarget = process.env.TURBINE_API_TARGET || 'http://127.0.0.1:5000';
const demoTarget = process.env.TURBINE_DEMO_API_TARGET || apiTarget;
const proxy = { '/api/demo': {target:demoTarget, changeOrigin:true}, '/api': {target:apiTarget, changeOrigin:true}, '/socket.io': {target:apiTarget, ws:true, changeOrigin:true} };
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5178,
    proxy,
    strictPort: false // Allow Vite to try next available port if 5178 is taken
  },
  preview: { proxy },
  // Exclude markdown files from being processed
  build: {
    rollupOptions: {
      external: (id) => {
        return id.endsWith('.md') || id.includes('/docs/') || id.includes('README')
      }
    }
  }
})
