import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ArrowLeft, Download, Link2, Network, Pencil, Trash2 } from 'lucide-react'
import { api, saveBlob } from '../api/client'
import { useGet, useMutate } from '../api/hooks'
import type { EvidenceDetail } from '../api/types'
import { useActiveAssessment } from '../auth/ActiveAssessment'
import { EvidenceEditModal } from '../components/forms'
import { LinkedList, LinkPicker } from '../components/links'
import { useToast } from '../components/toast'
import { Button, Card, ConfirmDialog, ErrorState, FormError, PageHeading, Spinner } from '../components/ui'
import { formatBytes, formatDate } from '../lib/format'

const TEXT_PREVIEW_LIMIT = 200_000

/** Previews are fetched with the bearer token, never through a public URL. */
function Preview({ id, kind, filename }: { id: string; kind: 'image' | 'text' | 'none'; filename: string }) {
  const [src, setSrc] = useState<string | null>(null)
  const [text, setText] = useState<string | null>(null)
  const [err, setErr] = useState<unknown>(null)
  useEffect(() => {
    if (kind === 'none') return
    let url: string | null = null
    let cancelled = false
    api.blob(`/evidence/${id}/content`).then(async ({ blob }) => {
      if (cancelled) return
      if (kind === 'image') { url = URL.createObjectURL(blob); setSrc(url) }
      else setText((await blob.slice(0, TEXT_PREVIEW_LIMIT).text()) + (blob.size > TEXT_PREVIEW_LIMIT ? '\n\n… preview truncated, download the file to see everything.' : ''))
    }).catch(e => { if (!cancelled) setErr(e) })
    return () => { cancelled = true; if (url) URL.revokeObjectURL(url) }
  }, [id, kind])
  if (kind === 'none') return <p className="muted-text">No inline preview for this file type. Download it to view it.</p>
  if (err) return <FormError error={err} />
  if (kind === 'image') return src ? <img className="evidence-image" src={src} alt={`Preview of ${filename}`} /> : <Spinner />
  return text === null ? <Spinner /> : <pre className="evidence-text" tabIndex={0} aria-label={`Contents of ${filename}`}>{text}</pre>
}

export default function EvidenceDetailPage() {
  const { id = '' } = useParams()
  const toast = useToast()
  const navigate = useNavigate()
  const { assessments, select } = useActiveAssessment()
  const q = useGet<EvidenceDetail>(`/evidence/${id}`)
  const [modal, setModal] = useState<null | 'edit' | 'delete' | 'finding' | 'asset'>(null)
  const del = useMutate(() => api.del(`/evidence/${id}`))
  const [dlErr, setDlErr] = useState<unknown>(null)
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorState error={q.error} onRetry={() => void q.refetch()} />
  const e = q.data!
  const readOnly = assessments.find(a => a.id === e.assessment_id)?.is_archived ?? false
  const download = async () => {
    setDlErr(null)
    try { const { blob } = await api.blob(`/evidence/${e.id}/content`, { download: true }); saveBlob(blob, e.filename) } catch (x) { setDlErr(x) }
  }
  return (
    <section className="page-section">
      <Link to="/evidence" className="back-link" onClick={() => select(e.assessment_id)}><ArrowLeft size={14} /> Evidence</Link>
      <PageHeading eyebrow="EVIDENCE" title={e.filename} description={`${formatBytes(e.size_bytes)} · ${e.content_type}`}
        actions={<>
          <Button onClick={() => { select(e.assessment_id); navigate(`/graph?focus=evidence:${e.id}`) }}><Network size={14} /> View in graph</Button>
          <Button onClick={() => void download()}><Download size={14} /> Download</Button>
          <Button disabled={readOnly} onClick={() => setModal('edit')}><Pencil size={14} /> Edit</Button>
          <Button variant="danger" disabled={readOnly} onClick={() => setModal('delete')}><Trash2 size={14} /> Delete</Button>
        </>} />
      <FormError error={dlErr} />
      <div className="detail-grid">
        <div className="detail-main">
          <Card title="Preview"><Preview id={e.id} kind={e.preview} filename={e.filename} /></Card>
          <Card title="Details">
            <dl className="kv-list">
              <dt>Collected</dt><dd>{formatDate(e.collected_at, true)}</dd><dt>Uploaded</dt><dd>{formatDate(e.created_at, true)}</dd>
              <dt>SHA-256</dt><dd className="mono wrap">{e.sha256}</dd>
            </dl>
            <h4 className="sub-h">Description</h4>{e.description ? <p className="prewrap">{e.description}</p> : <p className="muted-text">No description.</p>}
          </Card>
        </div>
        <div className="detail-side">
          <Card title="Supports findings" actions={<Button disabled={readOnly} onClick={() => setModal('finding')}><Link2 size={14} /> Link</Button>}>
            <LinkedList items={e.findings} empty="Not linked to any finding." canEdit={!readOnly} />
          </Card>
          <Card title="Captured from" actions={<Button disabled={readOnly} onClick={() => setModal('asset')}><Link2 size={14} /> Link</Button>}>
            <LinkedList items={[...e.assets, ...e.services]} empty="Not linked to an asset." canEdit={!readOnly} />
          </Card>
          {e.notes_linked.length > 0 && <Card title="Notes"><LinkedList items={e.notes_linked} empty="" canEdit={false} showConfidence={false} /></Card>}
        </div>
      </div>
      {modal === 'edit' && <EvidenceEditModal evidence={e} onClose={() => setModal(null)} />}
      {modal === 'finding' && <LinkPicker assessmentId={e.assessment_id} title="Link to a finding" exclude={e.findings.map(x => x.id)} pick={{ type: 'finding', path: '/findings', label: x => `${x.display_id} ${x.title}` }}
        build={fid => ({ source_type: 'evidence', source_id: e.id, target_type: 'finding', target_id: fid, relation_type: 'supports' })} onClose={() => setModal(null)} />}
      {modal === 'asset' && <LinkPicker assessmentId={e.assessment_id} title="Link to an asset" exclude={e.assets.map(x => x.id)} pick={{ type: 'asset', path: '/assets', label: x => x.name }}
        build={aid => ({ source_type: 'evidence', source_id: e.id, target_type: 'asset', target_id: aid, relation_type: 'captured_from' })} onClose={() => setModal(null)} />}
      {modal === 'delete' && (
        <ConfirmDialog title="Delete this evidence?" pending={del.isPending} error={del.error} onCancel={() => setModal(null)}
          onConfirm={() => del.mutate(undefined, { onSuccess: () => { toast('Evidence deleted.'); navigate('/evidence') } })}>
          <p>This permanently deletes <strong>{e.filename}</strong> and its stored file, and removes it from {e.findings.length} finding(s) and any reports.</p>
        </ConfirmDialog>
      )}
    </section>
  )
}
