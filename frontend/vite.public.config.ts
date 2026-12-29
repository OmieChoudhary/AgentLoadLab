import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  root: 'site',
  base: '/AgentLoadLab/',
  publicDir: 'generated/assets',
  preview: { host: '127.0.0.1' },
  server: { host: '127.0.0.1', fs: { allow: ['..'] } },
  plugins: [react()],
  build: {
    outDir: '../dist',
    emptyOutDir: true,
    rollupOptions: {
      output: { manualChunks: { react: ['react', 'react-dom/client'], charts: ['recharts'] } },
    },
  },
})
