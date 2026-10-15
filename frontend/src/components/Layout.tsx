import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import {
  BookOpen, Boxes, ChevronDown, ChevronRight, FileText, FolderOpen, GitBranch, LayoutDashboard, LogOut, Menu, Network,
  Moon, PanelLeftClose, PanelLeftOpen, Plus, Search, Settings2, Sun, ShieldAlert, Target, Briefcase, Archive,
} from 'lucide-react'
import { useAuth } from '../auth/AuthContext'
import { useActiveAssessment } from '../auth/ActiveAssessment'
import { CommandPalette } from './CommandPalette'
import { AssessmentFormModal } from './forms'
import { DemoBadge, ErrorState, IconButton, Spinner } from './ui'
import { humanize } from '../lib/format'
import { useMeta } from '../api/meta'
import { setPreference, useResolvedTheme } from '../lib/theme'

const NAV = [
  { to: '/', label: 'Overview', icon: LayoutDashboard, group: 'WORKSPACE', end: true },
  { to: '/assessments', label: 'Assessments', icon: Briefcase, group: 'WORKSPACE' },
  { to: '/graph', label: 'Knowledge graph', icon: Network, group: 'WORKSPACE' },
  { to: '/findings', label: 'Findings', icon: ShieldAlert, group: 'WORKSPACE' },
  { to: '/evidence', label: 'Evidence', icon: FolderOpen, group: 'WORKSPACE' },
  { to: '/assets', label: 'Assets', icon: Boxes, group: 'WORKSPACE' },
  { to: '/notes', label: 'Notes', icon: BookOpen, group: 'WORKSPACE' },
  { to: '/reports', label: 'Reports', icon: FileText, group: 'DELIVERABLES' },
]

const TITLES: [RegExp, string][] = [
  [/^\/$/, 'Overview'], [/^\/assessments/, 'Assessments'], [/^\/graph/, 'Knowledge graph'], [/^\/findings/, 'Findings'],
  [/^\/evidence/, 'Evidence'], [/^\/assets/, 'Assets & services'], [/^\/notes/, 'Notes'], [/^\/reports/, 'Reports'], [/^\/settings/, 'Settings'],
]

const readCollapsed = () => { try { return localStorage.getItem('reportx.sidebar') === 'collapsed' } catch { return false } }

function AssessmentSwitcher({ collapsed }: { collapsed: boolean }) {
  const { assessments, active, select, loading } = useActiveAssessment()
  const [open, setOpen] = useState(false)
  const [creating, setCreating] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  const navigate = useNavigate()
  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false) }
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('mousedown', onDown); document.addEventListener('keydown', onKey)
    return () => { document.removeEventListener('mousedown', onDown); document.removeEventListener('keydown', onKey) }
  }, [open])
  return (
    <div className="switcher" ref={ref}>
      <button className="assessment-switch" aria-haspopup="menu" aria-expanded={open} aria-label={`Current assessment: ${active?.name ?? 'none'}. Change assessment`} onClick={() => setOpen(o => !o)}>
        <div className="assessment-icon"><Target size={17} /></div>
        <div className="assessment-label">
          <strong>{loading ? 'Loading…' : active?.name ?? 'No assessment'}</strong>
          <small>{active ? `${humanize(active.status)}${active.is_archived ? ' · Archived' : ''}` : 'Create one to begin'}</small>
        </div>
        <ChevronDown size={15} aria-hidden />
      </button>
      {open && (
        <div className={`switcher-menu ${collapsed ? 'floating' : ''}`} role="menu" aria-label="Assessments">
          <div className="switcher-list">
            {assessments.map(a => (
              <button key={a.id} role="menuitemradio" aria-checked={a.id === active?.id} className={`switcher-item ${a.id === active?.id ? 'current' : ''}`}
                onClick={() => { select(a.id); setOpen(false) }}>
                <span>{a.name}</span>{a.is_demo && <DemoBadge />}{a.is_archived && <Archive size={13} aria-label="Archived" />}
              </button>
            ))}
            {!assessments.length && <div className="switcher-empty">No assessments yet.</div>}
          </div>
          <button role="menuitem" className="switcher-item action" onClick={() => { setOpen(false); setCreating(true) }}><Plus size={14} /> New assessment</button>
          <button role="menuitem" className="switcher-item action" onClick={() => { setOpen(false); navigate('/assessments') }}>Manage assessments</button>
        </div>
      )}
      {creating && <AssessmentFormModal onClose={() => setCreating(false)} onSaved={a => select(a.id)} />}
    </div>
  )
}

export default function Layout() {
  const { user, logout } = useAuth()
  const { active, readOnly, error, refetch, loading } = useActiveAssessment()
  const meta = useMeta()
  const theme = useResolvedTheme()
  const [collapsed, setCollapsed] = useState(readCollapsed)
  const [navOpen, setNavOpen] = useState(false)
  const [palette, setPalette] = useState(false)
  const { pathname } = useLocation()
  useEffect(() => setNavOpen(false), [pathname])
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setPalette(p => !p) } }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])
  const toggle = () => setCollapsed(c => { try { localStorage.setItem('reportx.sidebar', c ? 'open' : 'collapsed') } catch { /* ignore */ } return !c })
  const title = TITLES.find(([re]) => re.test(pathname))?.[1] ?? 'ReportX'
  const initials = (user?.display_name ?? '?').split(/\s+/).map(p => p[0]).slice(0, 2).join('').toUpperCase()

  return (
    <div className={`app-shell ${collapsed ? 'sidebar-collapsed' : ''} ${navOpen ? 'nav-open' : ''}`}>
      <a className="skip-link" href="#main">Skip to main content</a>
      {navOpen && <div className="nav-scrim" onClick={() => setNavOpen(false)} aria-hidden />}
      <aside className="sidebar" aria-label="Primary">
        <div className="sidebar-top">
          <Link to="/" className="brand" aria-label="ReportX home">
            <div className="brand-mark"><GitBranch size={19} /></div>
            <div className="brand-word">Report<span>X</span><small>SECURITY WORKSPACE</small></div>
          </Link>
          <IconButton label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} className="collapse-btn" onClick={toggle}>
            {collapsed ? <PanelLeftOpen size={16} /> : <PanelLeftClose size={16} />}
          </IconButton>
        </div>
        <AssessmentSwitcher collapsed={collapsed} />
        <nav className="nav-list" aria-label="Sections">
          {['WORKSPACE', 'DELIVERABLES'].map(group => (
            <div key={group} className="nav-group">
              <div className="nav-heading">{group}</div>
              {NAV.filter(n => n.group === group).map(n => (
                <NavLink key={n.to} to={n.to} end={n.end} className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`} title={collapsed ? n.label : undefined}>
                  <n.icon size={17} aria-hidden /><span>{n.label}</span>
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <NavLink to="/settings" className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`} title={collapsed ? 'Settings' : undefined}><Settings2 size={17} aria-hidden /><span>Settings</span></NavLink>
          <div className="profile">
            <div className="avatar" aria-hidden>{initials}</div>
            <div className="profile-copy"><strong>{user?.display_name}</strong><small>{user?.email}</small></div>
            <IconButton label="Sign out" onClick={() => void logout()}><LogOut size={16} /></IconButton>
          </div>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <IconButton label="Open navigation" className="menu-btn" onClick={() => setNavOpen(true)}><Menu size={19} /></IconButton>
          <div className="breadcrumbs"><span>Workspace</span><ChevronRight size={14} aria-hidden /><strong aria-current="page">{title}</strong></div>
          <div className="top-actions">
            <button className="search-trigger" onClick={() => setPalette(true)} aria-label="Search (Ctrl or Command K)">
              <Search size={15} aria-hidden /><span>Search anything…</span><kbd>Ctrl K</kbd>
            </button>
            <IconButton label={theme === 'light' ? 'Switch to dark mode' : 'Switch to light mode'} className="theme-toggle" onClick={() => setPreference(theme === 'light' ? 'dark' : 'light')}>
              {theme === 'light' ? <Moon size={16} /> : <Sun size={16} />}
            </IconButton>
            <div className="avatar small" aria-hidden title={user?.display_name}>{initials}</div>
          </div>
        </header>
        {meta.data?.demo_mode && <div className="banner-readonly" role="status"><strong>Public demo.</strong> Everything here is synthetic sample data and the server blocks all edits. Run ReportX yourself to create and change data.</div>}
        {readOnly && active && <div className="banner-readonly" role="status"><Archive size={15} aria-hidden /> <strong>{active.name}</strong> is archived and read-only. <Link to={`/assessments/${active.id}`}>Unarchive it</Link> to make changes.</div>}
        <main id="main" className="page-content" tabIndex={-1}>
          {error && !loading ? <ErrorState error={error} onRetry={refetch} /> : loading ? <Spinner /> : <Outlet />}
        </main>
        <footer className="app-footer"><span>Signed in as {user?.email}</span><span>ReportX <b>·</b> v0.2.0</span></footer>
      </div>
      {palette && <CommandPalette onClose={() => setPalette(false)} />}
    </div>
  )
}
