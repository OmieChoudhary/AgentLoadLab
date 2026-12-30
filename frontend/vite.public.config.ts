import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  root: 'site',
  base: '/AgentLoadLab/',
  publicDir: 'generated/assets',
  preview: { host: '127.0.0.1' },
  server: { host: '127.0.0.1', fs: { allow: ['..'] } },
  plugins: [
    react(),
    {
      name: 'project-sitemap',
      generateBundle() {
        this.emitFile({
          type: 'asset',
          fileName: 'sitemap.xml',
          source:
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://omiechoudhary.github.io/AgentLoadLab/</loc></url></urlset>',
        })
      },
    },
  ],
  build: {
    outDir: '../dist',
    emptyOutDir: true,
    rollupOptions: {
      output: { manualChunks: { react: ['react', 'react-dom/client'], charts: ['recharts'] } },
    },
  },
})
