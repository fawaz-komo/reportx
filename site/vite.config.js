import { defineConfig } from 'vite'

// base './' makes every asset URL relative, so the same build works at a domain root (Vercel, custom
// domain) and under a GitHub Pages project path (https://<user>.github.io/<repo>/) without changes.
export default defineConfig({ base: './', build: { outDir: 'dist', assetsInlineLimit: 0 } })
