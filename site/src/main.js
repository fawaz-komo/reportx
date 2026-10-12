import '@fontsource-variable/dm-sans'
import '@fontsource-variable/space-grotesk'
import './site.css'
import pkg from '../package.json'

const env = import.meta.env
const repo = (env.VITE_REPO_URL || '').replace(/\/+$/, '')
const app = env.VITE_APP_URL || ''
const docs = env.VITE_DOCS_URL || (repo ? `${repo}#readme` : '')
const file = f => (repo ? `${repo}/blob/main/${f}` : '')

// Each link is shown only when its target is configured, so the page never ships a dead button.
const targets = {
  repo, app, docs,
  install: file('docs/INSTALL.md'),
  contributing: file('CONTRIBUTING.md'),
  issues: repo ? `${repo}/issues` : '',
  security: file('SECURITY.md'),
  changelog: file('CHANGELOG.md'),
}
document.querySelectorAll('[data-link]').forEach(el => {
  const url = targets[el.dataset.link]
  if (!url) return
  el.href = url
  el.hidden = false
  if (/^https?:/.test(url)) { el.target = '_blank'; el.rel = 'noopener noreferrer' }
})
document.querySelectorAll('[data-version]').forEach(el => { el.textContent = pkg.version })
document.querySelectorAll('[data-license]').forEach(el => { el.textContent = 'not yet chosen (see docs/LICENSE-RECOMMENDATION.md)' })
if (!app) document.getElementById('live-note').hidden = false
if (!repo || !app) document.getElementById('links-note').hidden = false
