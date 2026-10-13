import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ArrowLeft, Link2, Network, Pencil, Plus, Trash2 } from 'lucide-react'
import { api } from '../api/client'
import { useGet, useMutate } from '../api/hooks'
import type { FindingDetail, Remediation } from '../api/types'
import { useActiveAssessment } from '../auth/ActiveAssessment'
import { EvidenceUploadModal, FindingFormModal, RemediationFormModal } from '../components/forms'
import { LinkedList, LinkPicker } from '../components/links'
import { useToast } from '../components/toast'
import { Button, Card, ConfirmDialog, ErrorState, PageHeading, SeverityBadge, Spinner, StatusBadge } from '../components/ui'
import { formatDate, humanize } from '../lib/format'

export default function FindingDetailPage() {
  const { id = '' } = useParams()
  const toast = useToast()
  const navigate = useNavigate()
  const { assessments, select } = useActiveAssessment()
  const q = useGet<FindingDetail>(`/findings/${id}`)
  const [modal, setModal] = useState<null | 'edit' | 'delete' | 'remediation' | 'upload' | 'link-evidence' | 'link-asset'>(null)
  const [editRem, setEditRem] = useState<Remediation | null>(null)
  const [delRem, setDelRem] = useState<Remediation | null>(null)
  const del = useMutate(() => api.del(`/findings/${id}`))
  const delRemM = useMutate((rid: string) => api.del(`/remediations/${rid}`))
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorState error={q.error} onRetry={() => void q.refetch()} />
  const f = q.data!
  const readOnly = assessments.find(a => a.id === f.assessment_id)?.is_archived ?? false
  const aid = f.assessment_id
  return (
    <section className="page-section">
      <Link to="/findings" className="back-link" onClick={() => select(aid)}><ArrowLeft size={14} /> Findings</Link>
      <PageHeading eyebrow={f.display_id} title={f.title}
        actions={<>
          <Button onClick={() => { select(aid); navigate(`/graph?focus=finding:${f.id}`) }}><Network size={14} /> View in graph</Button>
          <Button disabled={readOnly} onClick={() => setModal('edit')}><Pencil size={14} /> Edit</Button>
          <Button variant="danger" disabled={readOnly} onClick={() => setModal('delete')}><Trash2 size={14} /> Delete</Button>
        </>} />
      <div className="detail-grid">
        <div className="detail-main">
          <Card title="Details">
            <div className="badge-row"><SeverityBadge value={f.severity} /><StatusBadge value={f.status} />{f.likelihood && <span className="tag blue">Likelihood: {humanize(f.likelihood)}</span>}</div>
            <dl className="kv-list">
              <dt>CVSS score</dt><dd>{f.cvss_score != null ? f.cvss_score.toFixed(1) : '—'}</dd>
              <dt>CVSS vector</dt><dd className="mono">{f.cvss_vector ?? '—'}</dd>
              <dt>Weakness</dt><dd>{f.cwe ?? '—'}</dd>
              <dt>Created</dt><dd>{formatDate(f.created_at, true)}</dd>
              <dt>Updated</dt><dd>{formatDate(f.updated_at, true)}</dd>
            </dl>
            {[['Description', f.description], ['Impact', f.impact], ['Reproduction steps', f.reproduction_steps]].map(([h, body]) => (
              <div key={h}><h4 className="sub-h">{h}</h4>{body ? <p className="prewrap">{body}</p> : <p className="muted-text">Not provided.</p>}</div>
            ))}
            <h4 className="sub-h">References</h4>
            {f.references.length ? <ul className="plain-list">{f.references.map((r, i) => <li key={i} className="prewrap">{r}</li>)}</ul> : <p className="muted-text">None.</p>}
          </Card>
          <Card title="Remediation" subtitle="Recommended fixes" actions={<Button disabled={readOnly} onClick={() => setModal('remediation')}><Plus size={14} /> Add</Button>}>
            {f.remediations.length === 0 ? <p className="muted-text">No remediation recorded yet.</p> : f.remediations.map(r => (
              <article className="remediation" key={r.id}>
                <header><strong>{r.title}</strong><span className="tag green">{humanize(r.priority)}</span><StatusBadge value={r.status} />
                  {!readOnly && <span className="row-actions"><Button variant="ghost" onClick={() => setEditRem(r)}>Edit</Button><Button variant="ghost" onClick={() => setDelRem(r)}>Delete</Button></span>}</header>
                {r.description && <p className="prewrap">{r.description}</p>}
              </article>
            ))}
          </Card>
        </div>
        <div className="detail-side">
          <Card title="Affected" actions={<Button disabled={readOnly} onClick={() => setModal('link-asset')}><Link2 size={14} /> Link</Button>}>
            <LinkedList items={[...f.affected_assets, ...f.affected_services]} empty="No assets or services linked." canEdit={!readOnly} />
          </Card>
          <Card title="Evidence" actions={<><Button disabled={readOnly} onClick={() => setModal('link-evidence')}><Link2 size={14} /> Link</Button><Button disabled={readOnly} onClick={() => setModal('upload')}>Upload</Button></>}>
            <LinkedList items={f.evidence} empty="No evidence supports this finding yet." canEdit={!readOnly} />
          </Card>
          {f.related_findings.length > 0 && <Card title="Related findings"><LinkedList items={f.related_findings} empty="" canEdit={!readOnly} /></Card>}
          {f.notes_linked.length > 0 && <Card title="Notes"><LinkedList items={f.notes_linked} empty="" canEdit={false} showConfidence={false} /></Card>}
        </div>
      </div>
      {modal === 'edit' && <FindingFormModal assessmentId={aid} finding={f} onClose={() => setModal(null)} />}
      {modal === 'remediation' && <RemediationFormModal findingId={f.id} onClose={() => setModal(null)} />}
      {editRem && <RemediationFormModal findingId={f.id} remediation={editRem} onClose={() => setEditRem(null)} />}
      {modal === 'upload' && <EvidenceUploadModal assessmentId={aid} defaultFindingId={f.id} onClose={() => setModal(null)} />}
      {modal === 'link-evidence' && <LinkPicker assessmentId={aid} title="Link existing evidence" exclude={f.evidence.map(e => e.id)} pick={{ type: 'evidence', path: '/evidence', label: x => x.filename }}
        build={eid => ({ source_type: 'evidence', source_id: eid, target_type: 'finding', target_id: f.id, relation_type: 'supports' })} onClose={() => setModal(null)} />}
      {modal === 'link-asset' && <LinkPicker assessmentId={aid} title="Link an affected asset" exclude={f.affected_assets.map(e => e.id)} pick={{ type: 'asset', path: '/assets', label: x => x.name }}
        build={id2 => ({ source_type: 'finding', source_id: f.id, target_type: 'asset', target_id: id2, relation_type: 'affects' })} onClose={() => setModal(null)} />}
      {modal === 'delete' && (
        <ConfirmDialog title={`Delete ${f.display_id}?`} pending={del.isPending} error={del.error} onCancel={() => setModal(null)}
          onConfirm={() => del.mutate(undefined, { onSuccess: () => { toast('Finding deleted.'); navigate('/findings') } })}>
          <p>This deletes <strong>{f.title}</strong>, its {f.remediations.length} remediation recommendation(s) and its relationships. Evidence files stay in the assessment but are no longer linked to this finding.</p>
        </ConfirmDialog>
      )}
      {delRem && <ConfirmDialog title="Delete remediation?" pending={delRemM.isPending} error={delRemM.error} onCancel={() => setDelRem(null)}
        onConfirm={() => delRemM.mutate(delRem.id, { onSuccess: () => { toast('Remediation deleted.'); setDelRem(null) } })}><p>Delete “{delRem.title}”?</p></ConfirmDialog>}
    </section>
  )
}
