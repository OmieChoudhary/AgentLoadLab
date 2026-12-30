import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig(({ mode, command }) => {
  const address = loadEnv(mode, 'site').VITE_PUBLIC_CONTACT?.trim()
  if (
    command === 'build' &&
    address &&
    (!/^[a-z0-9._%+-]+@[a-z0-9.-]+[.][a-z]{2,}$/i.test(address) || /example[.]com$|noreply/i.test(address))
  )
    throw Error('Use an approved public business mailbox or leave VITE_PUBLIC_CONTACT unset')
  return {
    root: 'site',
    define: { __LOCAL_DEMO__: JSON.stringify(command === 'serve' && mode === 'development') },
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
  }
})
