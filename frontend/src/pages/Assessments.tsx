import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Archive, ArchiveRestore, Check, Pencil, Plus, Trash2 } from 'lucide-react'
import { api } from '../api/client'
import { useGet, useMutate } from '../api/hooks'
import type { Assessment, Page } from '../api/types'
import { useActiveAssessment } from '../auth/ActiveAssessment'
import { AssessmentFormModal } from '../components/forms'
import { useToast } from '../components/toast'
import { Button, Card, ConfirmDialog, DemoBadge, EmptyState, ErrorState, FilterSelect, PageHeading, Pagination, SearchInput, Spinner, StatusBadge, useDebounced } from '../components/ui'
import { ASSESSMENT_STATUSES, formatDate, humanize, plural } from '../lib/format'

export default function Assessments() {
  const { id } = useParams()
  return id ? <AssessmentDetail id={id} /> : <AssessmentList />
}

function AssessmentList() {
  const { select, activeId } = useActiveAssessment()
  const [q, setQ] = useState('')
  const [status, setStatus] = useState('')
  const [archived, setArchived] = useState<'exclude' | 'include' | 'only'>('exclude')
  const [page, setPage] = useState(1)
  const [creating, setCreating] = useState(false)
  const dq = useDebounced(q)
  const list = useGet<Page<Assessment>>('/assessments', { q: dq, status, archived, page, page_size: 25 }, { keepPrevious: true })
  const navigate = useNavigate()
  return (
    <section className="page-section">
      <PageHeading eyebrow="ENGAGEMENTS" title="Assessments" description="Each assessment keeps its own assets, findings, evidence and reports." actions={<Button variant="primary" onClick={() => setCreating(true)}><Plus size={16} /> New assessment</Button>} />
      <div className="table-toolbar">
        <SearchInput label="Search assessments" placeholder="Search name, client or scope…" value={q} onChange={v => { setQ(v); setPage(1) }} />
        <FilterSelect label="Status" all="All statuses" value={status} onChange={v => { setStatus(v); setPage(1) }} options={ASSESSMENT_STATUSES.map(s => ({ value: s, label: humanize(s) }))} />
        <FilterSelect label="Archived" all="Hide archived" value={archived === 'exclude' ? '' : archived} onChange={v => { setArchived((v || 'exclude') as typeof archived); setPage(1) }} options={[{ value: 'include', label: 'Include archived' }, { value: 'only', label: 'Archived only' }]} />
      </div>
      {list.isLoading ? <Spinner /> : list.error ? <ErrorState error={list.error} onRetry={() => void list.refetch()} /> : list.data!.items.length === 0 ? (
        <EmptyState title="No assessments match" action={<Button variant="primary" onClick={() => setCreating(true)}>New assessment</Button>}>Create an assessment to start recording assets and findings.</EmptyState>
      ) : (
        <div className="data-table-wrap"><table className="data-table">
          <thead><tr><th scope="col">Assessment</th><th scope="col">Status</th><th scope="col">Dates</th><th scope="col">Records</th><th scope="col"><span className="sr-only">Actions</span></th></tr></thead>
          <tbody>{list.data!.items.map(a => (
            <tr key={a.id} className="clickable" onClick={() => navigate(`/assessments/${a.id}`)}>
              <td><div className="cell-title"><Link to={`/assessments/${a.id}`} onClick={e => e.stopPropagation()}>{a.name}</Link>{a.is_demo && <DemoBadge />}</div><small>{a.client ?? 'No client'}{a.is_archived ? ' · Archived' : ''}</small></td>
              <td><StatusBadge value={a.status} /></td>
              <td className="date-cell">{formatDate(a.start_date)} → {formatDate(a.end_date)}</td>
              <td className="date-cell">{plural(a.counts.findings, 'finding')} · {plural(a.counts.assets, 'asset')} · {plural(a.counts.evidence, 'evidence item', 'evidence items')}</td>
              <td onClick={e => e.stopPropagation()}>{a.id === activeId ? <span className="current-tag"><Check size={13} /> Working in</span> : <Button variant="ghost" onClick={() => select(a.id)}>Work in this</Button>}</td>
            </tr>))}</tbody>
        </table></div>
      )}
      <Pagination page={list.data} onPage={setPage} shown="assessments" />
      {creating && <AssessmentFormModal onClose={() => setCreating(false)} onSaved={a => { select(a.id); navigate(`/assessments/${a.id}`) }} />}
    </section>
  )
}

function AssessmentDetail({ id }: { id: string }) {
  const toast = useToast()
  const navigate = useNavigate()
  const { select, activeId } = useActiveAssessment()
  const q = useGet<Assessment>(`/assessments/${id}`)
  const [editing, setEditing] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const archive = useMutate((a: Assessment) => api.post<Assessment>(`/assessments/${a.id}/${a.is_archived ? 'unarchive' : 'archive'}`))
  const del = useMutate(() => api.del(`/assessments/${id}`))
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorState error={q.error} onRetry={() => void q.refetch()} />
  const a = q.data!
  const c = a.counts
  return (
    <section className="page-section">
      <PageHeading eyebrow={a.is_archived ? 'ARCHIVED ASSESSMENT' : 'ASSESSMENT'} title={a.name} description={a.client ?? 'No client recorded'}
        actions={<>
          {activeId !== a.id && <Button onClick={() => select(a.id)}>Work in this assessment</Button>}
          <Button onClick={() => setEditing(true)} disabled={a.is_archived}><Pencil size={14} /> Edit</Button>
          <Button loading={archive.isPending} onClick={() => archive.mutate(a, { onSuccess: r => toast(r.is_archived ? 'Assessment archived. It is now read-only.' : 'Assessment restored.') })}>{a.is_archived ? <><ArchiveRestore size={14} /> Unarchive</> : <><Archive size={14} /> Archive</>}</Button>
          <Button variant="danger" onClick={() => setDeleting(true)}><Trash2 size={14} /> Delete</Button>
        </>} />
      <div className="detail-grid">
        <Card title="Overview">
          <dl className="kv-list">
            <dt>Status</dt><dd><StatusBadge value={a.status} /> {a.is_demo && <DemoBadge />}</dd>
            <dt>Dates</dt><dd>{formatDate(a.start_date)} → {formatDate(a.end_date)}</dd>
            <dt>Created</dt><dd>{formatDate(a.created_at, true)}</dd>
            <dt>Last updated</dt><dd>{formatDate(a.updated_at, true)}</dd>
          </dl>
          <h4 className="sub-h">Scope</h4><p className="prewrap">{a.scope || <span className="muted-text">Not recorded.</span>}</p>
          <h4 className="sub-h">Objectives</h4><p className="prewrap">{a.objectives || <span className="muted-text">Not recorded.</span>}</p>
          <h4 className="sub-h">Notes</h4><p className="prewrap">{a.notes || <span className="muted-text">None.</span>}</p>
        </Card>
        <Card title="Contents" subtitle="Records belonging to this assessment">
          <ul className="count-list">
            {[['Findings', c.findings, '/findings'], ['Assets', c.assets, '/assets'], ['Services', c.services, '/assets'], ['Evidence', c.evidence, '/evidence'], ['Notes', c.notes, '/notes'], ['Reports', c.reports, '/reports']].map(([l, n, to]) => (
              <li key={l as string}><Link to={to as string} onClick={() => select(a.id)}>{l}</Link><strong>{n}</strong></li>
            ))}
          </ul>
          <Link to="/graph" className="text-link" onClick={() => select(a.id)}>Open knowledge graph →</Link>
        </Card>
      </div>
      {editing && <AssessmentFormModal assessment={a} onClose={() => setEditing(false)} />}
      {deleting && (
        <ConfirmDialog title="Delete this assessment?" pending={del.isPending} error={del.error} requireText={a.name} confirmLabel="Delete permanently"
          onCancel={() => setDeleting(false)} onConfirm={() => del.mutate(undefined, { onSuccess: () => { toast('Assessment deleted.'); navigate('/assessments') } })}>
          <p>This permanently deletes <strong>{a.name}</strong> and everything in it: {plural(c.findings, 'finding')}, {plural(c.assets, 'asset')}, {plural(c.evidence, 'evidence file')} (including the stored files), {plural(c.notes, 'note')}, {plural(c.reports, 'report')} and all relationships. This cannot be undone.</p>
        </ConfirmDialog>
      )}
    </section>
  )
}
