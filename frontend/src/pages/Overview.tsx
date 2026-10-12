import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Activity, AlertTriangle, ArrowUpRight, Boxes, Bug, Clock3, FileText, Network, Plus, StickyNote, Target, Upload } from 'lucide-react'
import { useActiveAssessment } from '../auth/ActiveAssessment'
import { useAuth } from '../auth/AuthContext'
import { useGet } from '../api/hooks'
import type { DashboardStats } from '../api/types'
import { AssessmentFormModal, EvidenceUploadModal, FindingFormModal } from '../components/forms'
import { NeedsAssessment } from '../components/scope'
import { Button, Card, DemoBadge, ErrorState, SeverityBadge, Spinner, StatusBadge } from '../components/ui'
import { entityPath } from '../components/ui'
import { formatDate, greeting, humanize, SEVERITIES, timeAgo } from '../lib/format'

const ICONS: Record<string, typeof Bug> = { finding: Bug, evidence: FileText, note: StickyNote, asset: Boxes, report: FileText }

export default function Overview() {
  const { user } = useAuth()
  const { active, select } = useActiveAssessment()
  const navigate = useNavigate()
  const stats = useGet<DashboardStats>('/dashboard', { assessment_id: active?.id })
  const [modal, setModal] = useState<'assessment' | 'finding' | 'evidence' | null>(null)
  const first = user?.display_name.split(' ')[0] ?? ''
  const today = new Date().toLocaleDateString(undefined, { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' })

  return (
    <section className="page-section overview-page">
      <div className="welcome-row">
        <div><div className="eyebrow">{today.toUpperCase()}</div><h1>{greeting()}, {first}<span className="greeting-dot">.</span></h1><p>Here is the current state of your work.</p></div>
        <Button variant="primary" onClick={() => setModal('assessment')}><Plus size={16} /> New assessment</Button>
      </div>
      <NeedsAssessment>
        {a => {
          const readOnly = a.readOnly
          if (stats.isLoading) return <Spinner />
          if (stats.error) return <ErrorState error={stats.error} onRetry={() => void stats.refetch()} />
          const d = stats.data!
          const prog = d.assessment_progress.find(p => p.id === a.id)
          const t = d.totals
          const totalFindings = t.findings
          const metrics = [
            { label: 'Findings', value: t.findings, sub: `${d.findings_by_severity.critical + d.findings_by_severity.high} critical or high`, icon: Bug, tone: 'purple', to: '/findings' },
            { label: 'Evidence items', value: t.evidence, sub: 'Files linked to findings and assets', icon: FileText, tone: 'blue', to: '/evidence' },
            { label: 'Assets', value: t.assets, sub: `${t.services} services recorded`, icon: Boxes, tone: 'green', to: '/assets' },
            { label: 'Reports', value: t.reports, sub: `${t.notes} investigation notes`, icon: Target, tone: 'red', to: '/reports' },
          ]
          return (
            <>
              <div className="assessment-banner">
                <div className="banner-copy">
                  <div className="banner-status"><span className="live-dot" /> {readOnly ? 'ARCHIVED ASSESSMENT' : 'ACTIVE ASSESSMENT'} {active?.is_demo && <DemoBadge />}</div>
                  <h2>{a.name}</h2>
                  <p>{active?.client ? `${active.client} · ` : ''}{active?.scope ? active.scope.split('\n')[0].slice(0, 140) : 'No scope recorded yet.'}</p>
                  <div className="banner-meta">
                    <span><Clock3 size={14} /> {active?.start_date ? `Started ${formatDate(active.start_date)}` : 'No start date'}</span>
                    <span><Target size={14} /> {t.assets} assets</span>
                    <span><Activity size={14} /> {humanize(active?.status)}</span>
                  </div>
                </div>
                <div className="banner-progress">
                  <div className="progress-ring" role="img" aria-label={`${prog?.progress_pct ?? 0} percent of findings validated`}>
                    <svg viewBox="0 0 90 90" aria-hidden><circle cx="45" cy="45" r="37" /><circle className="ring-value" cx="45" cy="45" r="37" style={{ strokeDasharray: `${((prog?.progress_pct ?? 0) / 100) * 232.5} 232.5` }} /></svg>
                    <div><strong>{prog?.progress_pct ?? 0}%</strong><small>validated</small></div>
                  </div>
                  <Link to={`/assessments/${a.id}`} className="text-link">Open assessment <ArrowUpRight size={14} /></Link>
                </div>
              </div>

              <div className="metric-row">
                {metrics.map(m => (
                  <Link key={m.label} to={m.to} className="metric-card link">
                    <div className={`metric-icon ${m.tone}`}><m.icon size={17} /></div>
                    <div className="metric-label">{m.label}</div><div className="metric-value">{m.value}</div>
                    <div className="metric-bottom"><span>{m.sub}</span></div>
                  </Link>
                ))}
              </div>

              <div className="quick-actions">
                <Button onClick={() => setModal('finding')} disabled={readOnly}><Plus size={15} /> New finding</Button>
                <Button onClick={() => setModal('evidence')} disabled={readOnly}><Upload size={15} /> Add evidence</Button>
                <Button onClick={() => navigate('/graph')}><Network size={15} /> Open knowledge graph</Button>
                <Button onClick={() => navigate('/reports')}><FileText size={15} /> Build a report</Button>
              </div>

              <div className="overview-grid">
                <Card title="Findings by severity" subtitle={`${totalFindings} in ${a.name}`}>
                  {totalFindings === 0 ? <p className="muted-text">No findings yet.</p> : (
                    <div className="severity-chart">
                      {SEVERITIES.map(s => {
                        const n = d.findings_by_severity[s]
                        return (
                          <div className="chart-row" key={s}>
                            <div className="chart-label"><SeverityBadge value={s} /><span>{n}</span></div>
                            <div className="bar-track" aria-hidden><div className={`bar-fill ${s}`} style={{ width: `${n === 0 ? 0 : Math.max(4, (n / totalFindings) * 100)}%` }} /></div>
                          </div>
                        )
                      })}
                    </div>
                  )}
                </Card>
                <Card title="Outstanding work" subtitle={d.outstanding_total ? `${d.outstanding_total} item${d.outstanding_total === 1 ? '' : 's'} need attention` : 'Nothing outstanding'}>
                  {d.outstanding_tasks.length === 0 ? <p className="muted-text">Every finding is reviewed, evidenced and has a remediation.</p> : (
                    <ul className="task-list">
                      {d.outstanding_tasks.slice(0, 6).map((tk, i) => {
                        const to = tk.entity_type && tk.entity_id ? entityPath(tk.entity_type, tk.entity_id) : null
                        return <li key={i}><AlertTriangle size={14} aria-hidden />{to ? <Link to={to}>{tk.message}</Link> : <span>{tk.message}</span>}{tk.severity && <SeverityBadge value={tk.severity} />}</li>
                      })}
                    </ul>
                  )}
                </Card>
                <Card title="Recent activity" subtitle="Latest changes in this assessment">
                  {d.recent_activity.length === 0 ? <p className="muted-text">No activity yet.</p> : (
                    <div className="activity-list">
                      {d.recent_activity.slice(0, 6).map(r => {
                        const Icon = ICONS[r.type] ?? FileText
                        const to = entityPath(r.type, r.id)
                        return (
                          <div className="activity-item" key={`${r.type}${r.id}`}>
                            <div className={`activity-icon ${r.type}`}><Icon size={15} /></div>
                            <div className="activity-copy">{to ? <Link to={to}><strong>{r.title}</strong></Link> : <strong>{r.title}</strong>}<small>{humanize(r.type)}{r.subtitle ? ` · ${r.subtitle}` : ''}</small></div>
                            <time dateTime={r.updated_at}>{timeAgo(r.updated_at)}</time>
                          </div>
                        )
                      })}
                    </div>
                  )}
                </Card>
                <Card title="Finding status" subtitle="Where findings are in review">
                  <ul className="status-list">
                    {Object.entries(d.findings_by_status).map(([k, n]) => <li key={k}><StatusBadge value={k} /><strong>{n}</strong></li>)}
                  </ul>
                </Card>
              </div>
              {modal === 'finding' && <FindingFormModal assessmentId={a.id} onClose={() => setModal(null)} onSaved={f => navigate(`/findings/${f.id}`)} />}
              {modal === 'evidence' && <EvidenceUploadModal assessmentId={a.id} onClose={() => setModal(null)} onSaved={e => navigate(`/evidence/${e.id}`)} />}
            </>
          )
        }}
      </NeedsAssessment>
      {modal === 'assessment' && <AssessmentFormModal onClose={() => setModal(null)} onSaved={a => select(a.id)} />}
    </section>
  )
}
