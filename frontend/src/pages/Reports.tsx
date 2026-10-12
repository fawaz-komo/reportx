import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { FileText, Plus } from 'lucide-react'
import { useGet } from '../api/hooks'
import type { Page, Report } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { ReportCreateModal } from '../components/forms'
import { NeedsAssessment } from '../components/scope'
import { Button, EmptyState, ErrorState, PageHeading, Pagination, Spinner, StatusBadge } from '../components/ui'
import { formatDate, TEMPLATES } from '../lib/format'

export default function Reports() {
  return <NeedsAssessment>{a => <ReportList assessmentId={a.id} readOnly={a.readOnly} />}</NeedsAssessment>
}

function ReportList({ assessmentId, readOnly }: { assessmentId: string; readOnly: boolean }) {
  const { user } = useAuth()
  const [page, setPage] = useState(1)
  const [creating, setCreating] = useState(false)
  const navigate = useNavigate()
  const list = useGet<Page<Report>>('/reports', { assessment_id: assessmentId, page, page_size: 25 }, { keepPrevious: true })
  return (
    <section className="page-section">
      <PageHeading eyebrow="CLIENT DELIVERABLES" title="Reports" description="Assemble findings, evidence references and remediation into a client-ready report, rendered from your saved records."
        actions={<Button variant="primary" disabled={readOnly} onClick={() => setCreating(true)}><Plus size={16} /> New report</Button>} />
      {list.isLoading ? <Spinner /> : list.error ? <ErrorState error={list.error} onRetry={() => void list.refetch()} /> : list.data!.items.length === 0 ? (
        <>
          <EmptyState icon={<FileText size={22} />} title="No reports yet" action={!readOnly && <Button variant="primary" onClick={() => setCreating(true)}>Create a report</Button>}>Pick a template, choose what to include, preview it, then export Markdown or HTML.</EmptyState>
          <div className="template-grid">{TEMPLATES.map(t => <div key={t.value} className="template-card static"><strong>{t.label}</strong><p>{t.description}</p></div>)}</div>
        </>
      ) : (
        <div className="data-table-wrap"><table className="data-table"><thead><tr><th scope="col">Report</th><th scope="col">Template</th><th scope="col">Status</th><th scope="col">Contents</th><th scope="col">Updated</th></tr></thead>
          <tbody>{list.data!.items.map(r => (
            <tr key={r.id} className="clickable" onClick={() => navigate(`/reports/${r.id}`)}>
              <td><Link to={`/reports/${r.id}`} onClick={e => e.stopPropagation()}><strong>{r.title}</strong></Link><small className="table-subline">{r.author || 'No author'}</small></td>
              <td>{TEMPLATES.find(t => t.value === r.template)?.label}</td><td><StatusBadge value={r.status} /></td>
              <td className="date-cell">{r.finding_ids.length} findings · {r.evidence_ids.length} evidence</td><td className="date-cell">{formatDate(r.updated_at)}</td></tr>))}</tbody></table></div>
      )}
      <Pagination page={list.data} onPage={setPage} shown="reports" />
      {creating && <ReportCreateModal assessmentId={assessmentId} defaultAuthor={user?.preferences.report_author || user?.display_name || ''} onClose={() => setCreating(false)} onSaved={r => navigate(`/reports/${r.id}`)} />}
    </section>
  )
}
