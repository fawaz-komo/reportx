import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Plus, StickyNote } from 'lucide-react'
import { api } from '../api/client'
import { useGet, useMutate } from '../api/hooks'
import type { Note, Page } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { NoteFormModal } from '../components/forms'
import { NeedsAssessment } from '../components/scope'
import { useToast } from '../components/toast'
import { Button, ConfirmDialog, EmptyState, ErrorState, PageHeading, Pagination, SearchInput, Spinner, entityPath, useDebounced } from '../components/ui'
import { formatDate, humanize } from '../lib/format'
import { Link } from 'react-router-dom'

export default function Notes() {
  return <NeedsAssessment>{a => <NoteList assessmentId={a.id} readOnly={a.readOnly} />}</NeedsAssessment>
}

function NoteList({ assessmentId, readOnly }: { assessmentId: string; readOnly: boolean }) {
  const { user } = useAuth()
  const toast = useToast()
  const [params, setParams] = useSearchParams()
  const [q, setQ] = useState(''), [page, setPage] = useState(1)
  const [editing, setEditing] = useState<Note | 'new' | null>(null)
  const [deleting, setDeleting] = useState<Note | null>(null)
  const dq = useDebounced(q)
  const list = useGet<Page<Note>>('/notes', { assessment_id: assessmentId, q: dq, page, page_size: user?.preferences.page_size ?? 25 }, { keepPrevious: true })
  const del = useMutate((id: string) => api.del(`/notes/${id}`))
  const openId = params.get('open')
  const opened = useGet<Note>(openId ? `/notes/${openId}` : null)
  useEffect(() => {
    if (opened.data) { setEditing(opened.data); setParams({}, { replace: true }) }
  }, [opened.data, setParams])
  return (
    <section className="page-section">
      <PageHeading eyebrow="WORKING KNOWLEDGE" title="Investigation notes" description="Recon observations, hypotheses, commands and context, linked to the records they concern."
        actions={<Button variant="primary" disabled={readOnly} onClick={() => setEditing('new')}><Plus size={16} /> New note</Button>} />
      <div className="table-toolbar"><SearchInput label="Search notes" placeholder="Search title or content…" value={q} onChange={v => { setQ(v); setPage(1) }} /></div>
      {list.isLoading ? <Spinner /> : list.error ? <ErrorState error={list.error} onRetry={() => void list.refetch()} /> : list.data!.items.length === 0 ? (
        <EmptyState icon={<StickyNote size={22} />} title={dq ? 'No notes match' : 'No notes yet'} action={!dq && !readOnly && <Button variant="primary" onClick={() => setEditing('new')}>Write the first note</Button>}>Notes can reference assets, services, findings, evidence and remediation.</EmptyState>
      ) : (
        <div className="note-list">{list.data!.items.map(n => (
          <article key={n.id} className="note-card">
            <header><h3><button className="link-button" onClick={() => setEditing(n)}>{n.title}</button></h3><time dateTime={n.updated_at}>Updated {formatDate(n.updated_at, true)}</time></header>
            <p className="prewrap clamp">{n.content || <span className="muted-text">Empty note</span>}</p>
            <footer>
              <ul className="chip-list">{n.references.map(r => { const to = entityPath(r.type, r.id); return <li key={r.relationship_id ?? r.id} className="chip"><span className="chip-type">{humanize(r.type)}</span>{to ? <Link to={to}>{r.label}</Link> : r.label}</li> })}</ul>
              <span className="row-actions">{n.revision_count > 0 && <small className="muted-text">{n.revision_count} earlier version{n.revision_count === 1 ? '' : 's'}</small>}<Button variant="ghost" onClick={() => setEditing(n)}>{readOnly ? 'View' : 'Edit'}</Button>{!readOnly && <Button variant="ghost" onClick={() => setDeleting(n)}>Delete</Button>}</span>
            </footer>
          </article>))}</div>
      )}
      <Pagination page={list.data} onPage={setPage} shown="notes" />
      {editing && <NoteFormModal assessmentId={assessmentId} note={editing === 'new' ? undefined : editing} onClose={() => setEditing(null)} />}
      {deleting && <ConfirmDialog title="Delete note?" pending={del.isPending} error={del.error} onCancel={() => setDeleting(null)}
        onConfirm={() => del.mutate(deleting.id, { onSuccess: () => { toast('Note deleted.'); setDeleting(null) } })}><p>Delete “{deleting.title}” and its version history?</p></ConfirmDialog>}
    </section>
  )
}
