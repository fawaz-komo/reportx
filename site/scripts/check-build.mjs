// Verifies the production build: required sections exist, every referenced local asset was emitted,
// all asset URLs are relative (so a GitHub Pages project path works), and no placeholder links ship.
import { readFileSync, existsSync } from 'node:fs'
import { join } from 'node:path'
const dist = new URL('../dist/', import.meta.url).pathname
const fail = m => { console.error('FAIL', m); process.exitCode = 1 }
if (!existsSync(join(dist, 'index.html'))) { fail('dist/index.html missing: run `npm run build` first'); process.exit(1) }
const html = readFileSync(join(dist, 'index.html'), 'utf8')
for (const id of ['problem', 'features', 'workflow', 'security', 'roadmap', 'install']) if (!html.includes(`id="${id}"`)) fail(`missing section #${id}`)
const refs = [...html.matchAll(/(?:src|href)="([^"#]+)"/g)].map(m => m[1]).filter(u => !/^(https?:|mailto:)/.test(u))
for (const u of refs) {
  if (u.startsWith('/')) fail(`absolute URL breaks project-path hosting: ${u}`)
  else if (!existsSync(join(dist, u))) fail(`referenced file not in build: ${u}`)
}
if (/github\.com\/OWNER|your-username|example\.com\/reportx/.test(html)) fail('placeholder repository link found')
if (/testimonial|trusted by|customers/i.test(html)) fail('suspicious social-proof wording found')
console.log(process.exitCode ? 'site check FAILED' : `site check passed (${refs.length} local references verified)`)
