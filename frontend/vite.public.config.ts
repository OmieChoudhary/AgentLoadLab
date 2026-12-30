import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { deployment } from './deployment'

const site = deployment()

export default defineConfig({
  root: 'site',
  base: site.base,
  publicDir: 'generated/assets',
  preview: { host: '127.0.0.1' },
  server: { host: '127.0.0.1', fs: { allow: ['..'] } },
  plugins: [
    react(),
    {
      name: 'public-metadata',
      transformIndexHtml(html) {
        return html
          .replaceAll('__CANONICAL__', site.canonical)
          .replace('__SITE_URL__', site.url)
          .replace('__INDEXING__', site.indexable ? 'index,follow' : 'noindex,follow')
      },
      generateBundle() {
        this.emitFile({
          type: 'asset',
          fileName: 'sitemap.xml',
          source: `<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>${site.canonical}</loc></url></urlset>\n`,
        })
        this.emitFile({
          type: 'asset',
          fileName: 'robots.txt',
          source: `User-agent: *\nAllow: /\nSitemap: ${site.canonical}sitemap.xml\n`,
        })
        if (site.host === 'cloudflare') {
          this.emitFile({
            type: 'asset',
            fileName: '_headers',
            source: 'https://scaleahead-ai.pages.dev/*\n  X-Robots-Tag: noindex\n',
          })
        }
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
