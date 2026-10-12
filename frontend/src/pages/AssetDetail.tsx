import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ArrowLeft, Network, Pencil, Plus, Trash2 } from 'lucide-react'
import { api } from '../api/client'
import { useGet, useMutate } from '../api/hooks'
import type { AssetDetail, Service } from '../api/types'
import { useActiveAssessment } from '../auth/ActiveAssessment'
import { AssetFormModal, ServiceFormModal } from '../components/forms'
import { LinkedList } from '../components/links'
import { useToast } from '../components/toast'
import { Button, Card, ConfirmDialog, ErrorState, PageHeading, Spinner, StatusBadge } from '../components/ui'
import { humanize } from '../lib/format'

export default function AssetDetailPage() {
  const { id = '' } = useParams()
  const toast = useToast()
  const navigate = useNavigate()
  const { assessments, select } = useActiveAssessment()
  const q = useGet<AssetDetail>(`/assets/${id}`)
  const [modal, setModal] = useState<null | 'edit' | 'delete' | 'service'>(null)
  const [editSvc, setEditSvc] = useState<Service | null>(null)
  const [delSvc, setDelSvc] = useState<Service | null>(null)
  const del = useMutate(() => api.del(`/assets/${id}`))
  const delSvcM = useMutate((sid: string) => api.del(`/services/${sid}`))
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorState error={q.error} onRetry={() => void q.refetch()} />
  const a = q.data!
  const readOnly = assessments.find(x => x.id === a.assessment_id)?.is_archived ?? false
  return (
    <section className="page-section">
      <Link to="/assets" className="back-link" onClick={() => select(a.assessment_id)}><ArrowLeft size={14} /> Assets</Link>
      <PageHeading eyebrow={humanize(a.asset_type).toUpperCase()} title={a.name} description={a.address ?? undefined}
        actions={<>
          <Button onClick={() => { select(a.assessment_id); navigate(`/graph?focus=asset:${a.id}`) }}><Network size={14} /> View in graph</Button>
          <Button disabled={readOnly} onClick={() => setModal('edit')}><Pencil size={14} /> Edit</Button>
          <Button variant="danger" disabled={readOnly} onClick={() => setModal('delete')}><Trash2 size={14} /> Delete</Button>
        </>} />
      <div className="detail-grid">
        <div className="detail-main">
          <Card title="Services" subtitle="Ports and software exposed by this asset" actions={<Button disabled={readOnly} onClick={() => setModal('service')}><Plus size={14} /> Add service</Button>}>
            {a.services.length === 0 ? <p className="muted-text">No services recorded.</p> : (
              <div className="data-table-wrap flat"><table className="data-table"><thead><tr><th scope="col">Port</th><th scope="col">Service</th><th scope="col">Version</th><th scope="col">Notes</th><th scope="col"><span className="sr-only">Actions</span></th></tr></thead>
                <tbody>{a.services.map(s => (
                  <tr key={s.id}><td className="mono">{s.port}/{s.protocol}</td><td><strong>{s.name}</strong></td><td>{s.version ?? '—'}</td><td className="wrap">{s.notes || '—'}</td>
                    <td>{!readOnly && <span className="row-actions"><Button variant="ghost" onClick={() => setEditSvc(s)}>Edit</Button><Button variant="ghost" onClick={() => setDelSvc(s)}>Delete</Button></span>}</td></tr>))}</tbody></table></div>
            )}
          </Card>
          <Card title="Description">{a.description ? <p className="prewrap">{a.description}</p> : <p className="muted-text">No description.</p>}</Card>
        </div>
        <div className="detail-side">
          <Card title="Details"><dl className="kv-list"><dt>Scope</dt><dd><StatusBadge value={a.status} /></dd><dt>Type</dt><dd>{humanize(a.asset_type)}</dd></dl></Card>
          <Card title="Findings"><LinkedList items={a.findings} empty="No findings affect this asset." canEdit={false} /></Card>
          <Card title="Evidence"><LinkedList items={a.evidence} empty="No evidence captured from this asset." canEdit={false} /></Card>
          {a.notes_linked.length > 0 && <Card title="Notes"><LinkedList items={a.notes_linked} empty="" canEdit={false} showConfidence={false} /></Card>}
        </div>
      </div>
      {modal === 'edit' && <AssetFormModal assessmentId={a.assessment_id} asset={a} onClose={() => setModal(null)} />}
      {modal === 'service' && <ServiceFormModal assetId={a.id} onClose={() => setModal(null)} />}
      {editSvc && <ServiceFormModal assetId={a.id} service={editSvc} onClose={() => setEditSvc(null)} />}
      {delSvc && <ConfirmDialog title="Delete service?" pending={delSvcM.isPending} error={delSvcM.error} onCancel={() => setDelSvc(null)}
        onConfirm={() => delSvcM.mutate(delSvc.id, { onSuccess: () => { toast('Service deleted.'); setDelSvc(null) } })}><p>Delete {delSvc.name} on port {delSvc.port}/{delSvc.protocol} and its relationships?</p></ConfirmDialog>}
      {modal === 'delete' && (
        <ConfirmDialog title="Delete this asset?" pending={del.isPending} error={del.error} onCancel={() => setModal(null)}
          onConfirm={() => del.mutate(undefined, { onSuccess: () => { toast('Asset deleted.'); navigate('/assets') } })}>
          <p>This deletes <strong>{a.name}</strong>, its {a.services.length} service(s) and all relationships involving them. Findings and evidence are kept but lose these links.</p>
        </ConfirmDialog>
      )}
    </section>
  )
}
