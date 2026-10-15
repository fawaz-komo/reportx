import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Boxes, Plus, Upload } from 'lucide-react'
import { useGet } from '../api/hooks'
import type { Asset, Page } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { AssetFormModal } from '../components/forms'
import { NmapImportModal } from '../components/NmapImport'
import { NeedsAssessment } from '../components/scope'
import { Button, EmptyState, ErrorState, FilterSelect, PageHeading, Pagination, SearchInput, Spinner, StatusBadge, useDebounced } from '../components/ui'
import { ASSET_STATUSES, ASSET_TYPES, humanize } from '../lib/format'

export default function Assets() {
  return <NeedsAssessment>{a => <AssetList assessmentId={a.id} readOnly={a.readOnly} />}</NeedsAssessment>
}

function AssetList({ assessmentId, readOnly }: { assessmentId: string; readOnly: boolean }) {
  const { user } = useAuth()
  const [q, setQ] = useState(''), [status, setStatus] = useState(''), [type, setType] = useState(''), [page, setPage] = useState(1)
  const [creating, setCreating] = useState(false), [importing, setImporting] = useState(false)
  const dq = useDebounced(q)
  const navigate = useNavigate()
  const list = useGet<Page<Asset>>('/assets', { assessment_id: assessmentId, q: dq, status: status || undefined, asset_type: type || undefined, page, page_size: user?.preferences.page_size ?? 25 }, { keepPrevious: true })
  const filtered = !!(dq || status || type)
  return (
    <section className="page-section">
      <PageHeading eyebrow="ATTACK SURFACE" title="Assets & services" description="Organize in-scope hosts, domains, applications and the services they expose."
        actions={<><Button disabled={readOnly} onClick={() => setImporting(true)}><Upload size={16} /> Import Nmap</Button><Button variant="primary" disabled={readOnly} onClick={() => setCreating(true)}><Plus size={16} /> New asset</Button></>} />
      <div className="table-toolbar">
        <SearchInput label="Search assets" placeholder="Search name, address or description…" value={q} onChange={v => { setQ(v); setPage(1) }} />
        <FilterSelect label="Type" all="All types" value={type} onChange={v => { setType(v); setPage(1) }} options={ASSET_TYPES.map(t => ({ value: t, label: humanize(t) }))} />
        <FilterSelect label="Scope status" all="All statuses" value={status} onChange={v => { setStatus(v); setPage(1) }} options={ASSET_STATUSES.map(t => ({ value: t, label: humanize(t) }))} />
      </div>
      {list.isLoading ? <Spinner /> : list.error ? <ErrorState error={list.error} onRetry={() => void list.refetch()} /> : list.data!.items.length === 0 ? (
        <EmptyState icon={<Boxes size={22} />} title={filtered ? 'No assets match' : 'No assets yet'} action={!filtered && !readOnly && <Button variant="primary" onClick={() => setCreating(true)}>Add the first asset</Button>}>Assets are the hosts, domains and applications you test.</EmptyState>
      ) : (
        <div className="collection-grid">{list.data!.items.map(a => (
          <Link key={a.id} to={`/assets/${a.id}`} className="collection-card">
            <div className="collection-card-top"><div className="collection-file-icon blue"><Boxes size={20} /></div><StatusBadge value={a.status} /></div>
            <strong>{a.name}</strong><p>{humanize(a.asset_type)}{a.address ? ` · ${a.address}` : ''}</p>
            <div className="collection-card-foot"><small>{a.finding_count} finding{a.finding_count === 1 ? '' : 's'} · {a.service_count} service{a.service_count === 1 ? '' : 's'}</small></div>
          </Link>))}</div>
      )}
      <Pagination page={list.data} onPage={setPage} shown="assets" />
      {importing && <NmapImportModal assessmentId={assessmentId} onClose={() => setImporting(false)} />}
      {creating && <AssetFormModal assessmentId={assessmentId} onClose={() => setCreating(false)} onSaved={a => navigate(`/assets/${a.id}`)} />}
    </section>
  )
}
