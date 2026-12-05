import '@fontsource-variable/dm-sans'
import '@fontsource-variable/space-grotesk'
import './site.css'
import pkg from '../package.json'

const env = import.meta.env
const repo = (env.VITE_REPO_URL || 'https://github.com/fawaz-komo/reportx').replace(/\/+$/, '')
const app = env.VITE_APP_URL || ''
const docs = env.VITE_DOCS_URL || (repo ? `${repo}#readme` : '')
const file = f => (repo ? `${repo}/blob/main/${f}` : '')

// Each link is shown only when its target is configured, so the page never ships a dead button.
const targets = {
  repo, app, docs,
  install: file('docs/INSTALL.md'),
  contributing: file('CONTRIBUTING.md'),
  issues: repo ? `${repo}/issues` : '',
  adoption: file('docs/ADOPTION.md'),
  feedback: repo ? `${repo}/issues/new?template=adoption-feedback.yml` : '',
  security: file('SECURITY.md'),
  changelog: file('CHANGELOG.md'),
}
document.querySelectorAll('[data-link]').forEach(el => {
  const url = targets[el.dataset.link]
  if (!url) return
  el.href = url
  el.hidden = false
})
document.querySelectorAll('[data-version]').forEach(el => { el.textContent = pkg.version })
document.querySelectorAll('[data-license]').forEach(el => { el.textContent = 'Apache-2.0' })
if (!app) document.getElementById('live-note').hidden = false
if (!repo || !app) document.getElementById('links-note').hidden = false

// Reveal sections as they scroll into view. Without JavaScript (or with reduced motion) everything is simply visible.
const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches
const targets_ = document.querySelectorAll('.sec .card, .sec .feature, .sec .steps li, .sec h2, .sec .lead, .sec .ticks li')
if (!reduce && 'IntersectionObserver' in window) {
  const io = new IntersectionObserver(entries => {
    entries.forEach(e => { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target) } })
  }, { threshold: 0.12, rootMargin: '0px 0px -6% 0px' })
  targets_.forEach((el, i) => { el.classList.add('reveal'); el.style.setProperty('--d', `${(i % 4) * 70}ms`); io.observe(el) })
}
