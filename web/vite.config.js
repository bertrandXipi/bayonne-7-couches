import { defineConfig } from 'vite'

export default defineConfig({
  base: './',
  build: { target: 'es2020', chunkSizeWarningLimit: 900, assetsInlineLimit: 0 },
  server: { port: 5173, strictPort: true },
})
