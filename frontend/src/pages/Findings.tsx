import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Boxes, Bug, Plus, Upload } from 'lucide-react'
import { useGet } from '../api/hooks'
import type { Finding, Page } from '../api/types'
import { FindingFormModal } from '../components/forms'
import { ScannerImportModal } from '../components/ScannerImport'
import { NeedsAssessment } from '../components/scope'
import { Button, EmptyState, ErrorState, FilterSelect, PageHeading, Pagination, SearchInput, SeverityBadge, Spinner, StatusBadge, useDebounced } from '../components/ui'
import { FINDING_STATUSES, formatDate, humanize, SEVERITIES } from '../lib/format'
import { useAuth } from '../auth/AuthContext'

export default function Findings() {
  return <NeedsAssessment>{a => <FindingsList assessmentId={a.id} readOnly={a.readOnly} />}</NeedsAssessment>
}

function FindingsList({ assessmentId, readOnly }: { assessmentId: string; readOnly: boolean }) {
  const { user } = useAuth()
  const size = user?.preferences.page_size ?? 25
  const [q, setQ] = useState(''), [severity, setSeverity] = useState(''), [status, setStatus] = useState(''), [sort, setSort] = useState('updated_at'), [page, setPage] = useState(1)
  const [creating, setCreating] = useState(false), [importing, setImporting] = useState(false)
  const dq = useDebounced(q)
  const navigate = useNavigate()
  const reset = <T,>(set: (v: T) => void) => (v: T) => { set(v); setPage(1) }
  const list = useGet<Page<Finding>>('/findings', {
    assessment_id: assessmentId, q: dq, severity: severity || undefined, status: status || undefined, sort,
    order: sort === 'title' || sort === 'number' || sort === 'severity' ? 'asc' : 'desc', page, page_size: size,
  }, { keepPrevious: true })
  const all = useGet<Page<Finding>>('/findings', { assessment_id: assessmentId, page_size: 1 })
  const crit = useGet<Page<Finding>>('/findings', { assessment_id: assessmentId, severity: 'critical', page_size: 1 })
  const high = useGet<Page<Finding>>('/findings', { assessment_id: assessmentId, severity: 'high', page_size: 1 })
  const review = useGet<Page<Finding>>('/findings', { assessment_id: assessmentId, status: 'needs_review', page_size: 1 })
  const filtered = !!(dq || severity || status)
  return (
    <section className="page-section">
      <PageHeading eyebrow="ASSESSMENT RESULTS" title="Findings" description="Track validated vulnerabilities from discovery to remediation." actions={<><Button disabled={readOnly} onClick={() => setImporting(true)}><Upload size={16} /> Import scan</Button><Button variant="primary" disabled={readOnly} onClick={() => setCreating(true)}><Plus size={16} /> New finding</Button></>} />
      <div className="metric-row compact">
        {[['Total findings', all.data?.total], ['Critical', crit.data?.total], ['High', high.data?.total], ['Needs review', review.data?.total]].map(([l, n], i) => (
          <div className="metric-card" key={l as string}><span>{l}</span><strong className={i === 1 ? 'critical-number' : i === 2 ? 'high-number' : ''}>{n ?? '–'}</strong></div>
        ))}
      </div>
      <div className="table-toolbar">
        <SearchInput label="Search findings" placeholder="Search title, description, CWE or F-001…" value={q} onChange={reset(setQ)} />
        <FilterSelect label="Severity" all="All severities" value={severity} onChange={reset(setSeverity)} options={SEVERITIES.map(s => ({ value: s, label: humanize(s) }))} />
        <FilterSelect label="Status" all="All statuses" value={status} onChange={reset(setStatus)} options={FINDING_STATUSES.map(s => ({ value: s, label: humanize(s) }))} />
        <FilterSelect label="Sort by" all="Recently updated" value={sort === 'updated_at' ? '' : sort} onChange={v => { setSort(v || 'updated_at'); setPage(1) }} options={[{ value: 'severity', label: 'Severity' }, { value: 'number', label: 'ID' }, { value: 'title', label: 'Title' }, { value: 'cvss_score', label: 'CVSS score' }]} />
        {filtered && <Button variant="ghost" onClick={() => { setQ(''); setSeverity(''); setStatus('') }}>Clear filters</Button>}
      </div>
      {list.isLoading ? <Spinner /> : list.error ? <ErrorState error={list.error} onRetry={() => void list.refetch()} /> : list.data!.items.length === 0 ? (
        filtered ? <EmptyState icon={<Bug size={22} />} title="No findings match these filters" /> :
          <EmptyState icon={<Bug size={22} />} title="No findings yet" action={!readOnly && <Button variant="primary" onClick={() => setCreating(true)}>Create the first finding</Button>}>Record vulnerabilities as you validate them, then attach evidence.</EmptyState>
      ) : (
        <div className="data-table-wrap"><table className="data-table">
          <thead><tr><th scope="col">Finding</th><th scope="col">Severity</th><th scope="col">Affected</th><th scope="col">Status</th><th scope="col">Updated</th></tr></thead>
          <tbody>{list.data!.items.map(f => (
            <tr key={f.id} className="clickable" onClick={() => navigate(`/findings/${f.id}`)}>
              <td><div className="finding-cell"><div className={`finding-icon ${f.severity}`}><Bug size={16} /></div><div><Link to={`/findings/${f.id}`} onClick={e => e.stopPropagation()}><strong>{f.title}</strong></Link><small>{f.display_id}{f.cwe ? ` · ${f.cwe}` : ''}{f.cvss_score != null ? ` · CVSS ${f.cvss_score.toFixed(1)}` : ''}</small></div></div></td>
              <td><SeverityBadge value={f.severity} /></td>
              <td><span className="asset-cell"><Boxes size={14} />{f.affected.length ? <>{f.affected[0].label}{f.affected.length > 1 && <small> +{f.affected.length - 1}</small>}</> : <span className="muted-text">None linked</span>}</span></td>
              <td><StatusBadge value={f.status} /></td>
              <td className="date-cell">{formatDate(f.updated_at)}</td>
            </tr>))}</tbody>
        </table></div>
      )}
      <Pagination page={list.data} onPage={setPage} shown="findings" />
      {importing && <ScannerImportModal assessmentId={assessmentId} onClose={() => setImporting(false)} />}
      {creating && <FindingFormModal assessmentId={assessmentId} onClose={() => setCreating(false)} onSaved={f => navigate(`/findings/${f.id}`)} />}
    </section>
  )
}
