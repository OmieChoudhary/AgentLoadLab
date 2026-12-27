import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  build: {
    outDir: '../src/agentloadlab/dashboard_web',
    emptyOutDir: true,
    rollupOptions: { output: { manualChunks(id) {
      if (/node_modules[/](react|react-dom|scheduler)[/]/.test(id)) return 'react'
      if (id.includes('/node_modules/')) return 'charts-and-icons'
    } } },
  },
})
