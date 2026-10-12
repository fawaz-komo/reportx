import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { FileText, Image as ImageIcon, Upload } from 'lucide-react'
import { useGet } from '../api/hooks'
import type { Evidence, Page } from '../api/types'
import { EvidenceUploadModal } from '../components/forms'
import { NeedsAssessment } from '../components/scope'
import { Button, EmptyState, ErrorState, FilterSelect, PageHeading, Pagination, SearchInput, Spinner, useDebounced } from '../components/ui'
import { formatBytes, formatDate } from '../lib/format'
import { useAuth } from '../auth/AuthContext'

export default function EvidencePage() {
  return <NeedsAssessment>{a => <EvidenceList assessmentId={a.id} readOnly={a.readOnly} />}</NeedsAssessment>
}

function EvidenceList({ assessmentId, readOnly }: { assessmentId: string; readOnly: boolean }) {
  const { user } = useAuth()
  const [q, setQ] = useState(''), [kind, setKind] = useState(''), [page, setPage] = useState(1), [view, setView] = useState<'grid' | 'list'>('grid')
  const [uploading, setUploading] = useState(false)
  const dq = useDebounced(q)
  const navigate = useNavigate()
  const list = useGet<Page<Evidence>>('/evidence', { assessment_id: assessmentId, q: dq, kind: kind || undefined, page, page_size: user?.preferences.page_size ?? 25 }, { keepPrevious: true })
  const kindLabel = (e: Evidence) => e.content_type === 'application/pdf' ? 'PDF' : e.content_type.startsWith('image/') ? 'Image' : 'Text'
  return (
    <section className="page-section">
      <PageHeading eyebrow="PROOF & ARTIFACTS" title="Evidence library" description="Screenshots, request captures, command output and files tied to the work they support."
        actions={<Button variant="primary" disabled={readOnly} onClick={() => setUploading(true)}><Upload size={15} /> Upload evidence</Button>} />
      <div className="table-toolbar">
        <SearchInput label="Search evidence" placeholder="Search file name or description…" value={q} onChange={v => { setQ(v); setPage(1) }} />
        <FilterSelect label="Type" all="All types" value={kind} onChange={v => { setKind(v); setPage(1) }} options={[{ value: 'image', label: 'Images' }, { value: 'text', label: 'Text, logs & code' }, { value: 'pdf', label: 'PDF' }]} />
        <div className="view-toggle" role="group" aria-label="View">
          {(['grid', 'list'] as const).map(v => <button key={v} aria-pressed={view === v} className={view === v ? 'selected' : ''} onClick={() => setView(v)}>{v === 'grid' ? 'Grid' : 'List'}</button>)}
        </div>
      </div>
      {list.isLoading ? <Spinner /> : list.error ? <ErrorState error={list.error} onRetry={() => void list.refetch()} /> : list.data!.items.length === 0 ? (
        <EmptyState icon={<FileText size={22} />} title={dq || kind ? 'No evidence matches' : 'No evidence yet'} action={!readOnly && !dq && !kind && <Button variant="primary" onClick={() => setUploading(true)}>Upload the first file</Button>}>Evidence files are stored privately and are only available to you through the API.</EmptyState>
      ) : view === 'grid' ? (
        <div className="collection-grid">{list.data!.items.map(e => (
          <Link key={e.id} to={`/evidence/${e.id}`} className="collection-card">
            <div className="collection-card-top"><div className={`collection-file-icon ${e.preview === 'image' ? 'blue' : e.preview === 'text' ? 'amber' : 'red'}`}>{e.preview === 'image' ? <ImageIcon size={20} /> : <FileText size={20} />}</div><span className="tag purple">{kindLabel(e)}</span></div>
            <strong>{e.filename}</strong>
            <p>{formatBytes(e.size_bytes)} · {formatDate(e.collected_at ?? e.created_at)}</p>
            <div className="collection-card-foot"><small>{e.description ? e.description.slice(0, 90) : 'No description'}</small><small>{e.link_count} link{e.link_count === 1 ? '' : 's'}</small></div>
          </Link>))}</div>
      ) : (
        <div className="data-table-wrap"><table className="data-table"><thead><tr><th scope="col">File</th><th scope="col">Type</th><th scope="col">Size</th><th scope="col">Collected</th><th scope="col">Links</th></tr></thead>
          <tbody>{list.data!.items.map(e => <tr key={e.id} className="clickable" onClick={() => navigate(`/evidence/${e.id}`)}><td><Link to={`/evidence/${e.id}`} onClick={ev => ev.stopPropagation()}><strong>{e.filename}</strong></Link><small className="table-subline">{e.description.slice(0, 80)}</small></td><td>{kindLabel(e)}</td><td>{formatBytes(e.size_bytes)}</td><td className="date-cell">{formatDate(e.collected_at)}</td><td>{e.link_count}</td></tr>)}</tbody></table></div>
      )}
      <Pagination page={list.data} onPage={setPage} shown="evidence items" />
      {uploading && <EvidenceUploadModal assessmentId={assessmentId} onClose={() => setUploading(false)} onSaved={e => navigate(`/evidence/${e.id}`)} />}
    </section>
  )
}
