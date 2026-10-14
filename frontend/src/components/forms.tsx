import { useMemo, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { Paperclip, X } from 'lucide-react'
import { api, ApiError } from '../api/client'
import { useGet, useMutate } from '../api/hooks'
import type {
  Asset, Assessment, EdgeNodeType, Evidence, Finding, Note, NoteRevision, Page, Remediation, Report, Service, Severity,
  PickRecord,
} from '../api/types'
import { ASSESSMENT_STATUSES, ASSET_STATUSES, ASSET_TYPES, FINDING_STATUSES, humanize, isoToLocal, LIKELIHOODS, localToIso, PRIORITIES, PROTOCOLS, formatBytes, REMEDIATION_STATUSES, REPORT_STATUSES, SEVERITIES, TEMPLATES } from '../lib/format'
import { emptyToNull, fieldErrorLookup, splitLines } from '../lib/forms'
import { Modal } from './Modal'
import { useToast } from './toast'
import { Button, CheckList, FormError, SelectField, Spinner, TextArea, TextField } from './ui'

const opts = (values: readonly string[]) => values.map(v => ({ value: v, label: humanize(v) }))

interface ModalProps { onClose: () => void; onSaved?: (saved: { id: string }) => void }

/** Shared chrome: form element, footer with Cancel/Save, double-submit protection and error banner. */
function FormModal({ title, eyebrow, onClose, onSubmit, pending, error, submitLabel, size = 'md', children, extraFooter }: {
  title: string; eyebrow?: string; onClose: () => void; onSubmit: () => void; pending: boolean; error: unknown
  submitLabel: string; size?: 'sm' | 'md' | 'lg' | 'xl'; children: ReactNode; extraFooter?: ReactNode
}) {
  const submit = (e: FormEvent) => { e.preventDefault(); if (!pending) onSubmit() }
  return (
    <Modal title={title} eyebrow={eyebrow} onClose={onClose} size={size} busy={pending}>
      <form onSubmit={submit} noValidate={false}>
        {children}
        <FormError error={error} />
        <div className="modal-foot inline">
          {extraFooter}
          <Button onClick={onClose} disabled={pending}>Cancel</Button>
          <Button type="submit" variant="primary" loading={pending}>{submitLabel}</Button>
        </div>
      </form>
    </Modal>
  )
}

// ------------------------------------------------------------------ assessment
export function AssessmentFormModal({ assessment, onClose, onSaved }: ModalProps & { assessment?: Assessment }) {
  const toast = useToast()
  const [f, setF] = useState({
    name: assessment?.name ?? '', client: assessment?.client ?? '', scope: assessment?.scope ?? '', objectives: assessment?.objectives ?? '',
    start_date: assessment?.start_date ?? '', end_date: assessment?.end_date ?? '', status: assessment?.status ?? 'planning', notes: assessment?.notes ?? '',
  })
  const m = useMutate((body: Record<string, unknown>) => assessment ? api.patch<Assessment>(`/assessments/${assessment.id}`, body) : api.post<Assessment>('/assessments', body))
  const err = fieldErrorLookup(m.error)
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF(s => ({ ...s, [k]: e.target.value }))
  const submit = () => m.mutate(
    { ...f, client: emptyToNull(f.client), start_date: f.start_date || null, end_date: f.end_date || null },
    { onSuccess: saved => { toast(assessment ? 'Assessment updated.' : 'Assessment created.'); onSaved?.(saved); onClose() } },
  )
  return (
    <FormModal title={assessment ? 'Edit assessment' : 'New assessment'} eyebrow="ASSESSMENT" onClose={onClose} onSubmit={submit} pending={m.isPending} error={m.error} submitLabel={assessment ? 'Save changes' : 'Create assessment'} size="lg">
      <div className="form-grid">
        <TextField label="Name" required maxLength={200} value={f.name} onChange={set('name')} error={err('name')} data-autofocus />
        <TextField label="Client or organization" maxLength={200} value={f.client} onChange={set('client')} error={err('client')} />
        <SelectField label="Status" value={f.status} onChange={set('status')} options={opts(ASSESSMENT_STATUSES)} error={err('status')} />
        <div className="form-row">
          <TextField label="Start date" type="date" value={f.start_date} onChange={set('start_date')} error={err('start_date')} />
          <TextField label="End date" type="date" value={f.end_date} min={f.start_date || undefined} onChange={set('end_date')} error={err('end_date')} />
        </div>
      </div>
      <TextArea label="Scope" rows={3} value={f.scope} onChange={set('scope')} error={err('scope')} hint="In-scope targets and rules of engagement. Appears in reports." />
      <TextArea label="Objectives" rows={3} value={f.objectives} onChange={set('objectives')} error={err('objectives')} />
      <TextArea label="Notes" rows={3} value={f.notes} onChange={set('notes')} error={err('notes')} />
    </FormModal>
  )
}

// ------------------------------------------------------------------ asset + service
export function AssetFormModal({ assessmentId, asset, onClose, onSaved }: ModalProps & { assessmentId: string; asset?: Asset }) {
  const toast = useToast()
  const [f, setF] = useState({ name: asset?.name ?? '', asset_type: asset?.asset_type ?? 'host', address: asset?.address ?? '', description: asset?.description ?? '', status: asset?.status ?? 'in_scope' })
  const m = useMutate((body: Record<string, unknown>) => asset ? api.patch<Asset>(`/assets/${asset.id}`, body) : api.post<Asset>('/assets', { ...body, assessment_id: assessmentId }))
  const err = fieldErrorLookup(m.error)
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF(s => ({ ...s, [k]: e.target.value }))
  return (
    <FormModal title={asset ? 'Edit asset' : 'New asset'} eyebrow="ASSET" onClose={onClose} pending={m.isPending} error={m.error} submitLabel={asset ? 'Save changes' : 'Create asset'}
      onSubmit={() => m.mutate({ ...f, address: emptyToNull(f.address) }, { onSuccess: s => { toast(asset ? 'Asset updated.' : 'Asset created.'); onSaved?.(s); onClose() } })}>
      <TextField label="Name" required maxLength={255} value={f.name} onChange={set('name')} error={err('name')} hint="Hostname, domain, IP address or application name." data-autofocus />
      <div className="form-row">
        <SelectField label="Type" value={f.asset_type} onChange={set('asset_type')} options={opts(ASSET_TYPES)} error={err('asset_type')} />
        <SelectField label="Scope status" value={f.status} onChange={set('status')} options={opts(ASSET_STATUSES)} error={err('status')} />
      </div>
      <TextField label="Address or URL" maxLength={255} value={f.address} onChange={set('address')} error={err('address')} />
      <TextArea label="Description" rows={3} value={f.description} onChange={set('description')} error={err('description')} />
    </FormModal>
  )
}

export function ServiceFormModal({ assetId, service, onClose, onSaved }: ModalProps & { assetId: string; service?: Service }) {
  const toast = useToast()
  const [f, setF] = useState({ port: service ? String(service.port) : '', protocol: service?.protocol ?? 'tcp', name: service?.name ?? '', version: service?.version ?? '', notes: service?.notes ?? '' })
  const m = useMutate((body: Record<string, unknown>) => service ? api.patch<Service>(`/services/${service.id}`, body) : api.post<Service>(`/assets/${assetId}/services`, body))
  const err = fieldErrorLookup(m.error)
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF(s => ({ ...s, [k]: e.target.value }))
  return (
    <FormModal title={service ? 'Edit service' : 'Add service'} eyebrow="SERVICE" onClose={onClose} pending={m.isPending} error={m.error} submitLabel={service ? 'Save changes' : 'Add service'} size="sm"
      onSubmit={() => m.mutate({ port: Number(f.port), protocol: f.protocol, name: f.name, version: emptyToNull(f.version), notes: f.notes }, { onSuccess: s => { toast(service ? 'Service updated.' : 'Service added.'); onSaved?.(s); onClose() } })}>
      <div className="form-row">
        <TextField label="Port" required type="number" min={1} max={65535} value={f.port} onChange={set('port')} error={err('port')} data-autofocus />
        <SelectField label="Protocol" value={f.protocol} onChange={set('protocol')} options={PROTOCOLS.map(p => ({ value: p, label: p.toUpperCase() }))} error={err('protocol')} />
      </div>
      <TextField label="Service name" required maxLength={100} value={f.name} onChange={set('name')} error={err('name')} hint="For example https, ssh, postgresql." />
      <TextField label="Version" maxLength={100} value={f.version} onChange={set('version')} error={err('version')} />
      <TextArea label="Notes" rows={2} value={f.notes} onChange={set('notes')} error={err('notes')} />
    </FormModal>
  )
}

// ------------------------------------------------------------------ finding
const CVSS_PATTERN = 'CVSS:3\\.[01]/AV:[NALP]/AC:[LH]/PR:[NLH]/UI:[NR]/S:[UC]/C:[NLH]/I:[NLH]/A:[NLH]'

export function FindingFormModal({ assessmentId, finding, onClose, onSaved }: ModalProps & { assessmentId: string; finding?: Finding }) {
  const toast = useToast()
  const assets = useGet<Page<Asset>>('/assets', { assessment_id: assessmentId, page_size: 200, sort: 'name', order: 'asc' })
  const services = useGet<Page<Service>>('/services', { assessment_id: assessmentId, page_size: 200 })
  const [f, setF] = useState({
    title: finding?.title ?? '', severity: finding?.severity ?? 'medium', status: finding?.status ?? 'draft',
    description: finding?.description ?? '', impact: finding?.impact ?? '', likelihood: finding?.likelihood ?? '',
    reproduction_steps: finding?.reproduction_steps ?? '', references: (finding?.references ?? []).join('\n'),
    cwe: finding?.cwe ?? '', cvss_score: finding?.cvss_score != null ? String(finding.cvss_score) : '', cvss_vector: finding?.cvss_vector ?? '',
  })
  const [assetIds, setAssetIds] = useState<string[]>(finding?.affected.filter(a => a.type === 'asset').map(a => a.id) ?? [])
  const [serviceIds, setServiceIds] = useState<string[]>(finding?.affected.filter(a => a.type === 'service').map(a => a.id) ?? [])
  const m = useMutate((body: Record<string, unknown>) => finding ? api.patch<Finding>(`/findings/${finding.id}`, body) : api.post<Finding>('/findings', { ...body, assessment_id: assessmentId }))
  const err = fieldErrorLookup(m.error)
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF(s => ({ ...s, [k]: e.target.value }))
  const assetName = useMemo(() => new Map((assets.data?.items ?? []).map(a => [a.id, a.name])), [assets.data])
  const submit = () => m.mutate({
    title: f.title, severity: f.severity, status: f.status, description: f.description, impact: f.impact,
    likelihood: f.likelihood || null, reproduction_steps: f.reproduction_steps, references: splitLines(f.references),
    cwe: emptyToNull(f.cwe), cvss_score: f.cvss_score === '' ? null : Number(f.cvss_score), cvss_vector: emptyToNull(f.cvss_vector),
    affected_asset_ids: assetIds, affected_service_ids: serviceIds,
  }, { onSuccess: s => { toast(finding ? 'Finding updated.' : 'Finding created.'); onSaved?.(s); onClose() } })

  return (
    <FormModal title={finding ? `Edit ${finding.display_id}` : 'New finding'} eyebrow="FINDING" onClose={onClose} onSubmit={submit} pending={m.isPending} error={m.error} submitLabel={finding ? 'Save changes' : 'Create finding'} size="xl">
      <TextField label="Title" required maxLength={255} value={f.title} onChange={set('title')} error={err('title')} data-autofocus />
      <div className="form-row three">
        <SelectField label="Severity" value={f.severity} onChange={set('severity')} options={opts(SEVERITIES)} error={err('severity')} />
        <SelectField label="Status" value={f.status} onChange={set('status')} options={opts(FINDING_STATUSES)} error={err('status')} />
        <SelectField label="Likelihood" value={f.likelihood} onChange={set('likelihood')} options={opts(LIKELIHOODS)} placeholder="Not set" error={err('likelihood')} />
      </div>
      <div className="form-row three">
        <TextField label="CWE" value={f.cwe} onChange={set('cwe')} placeholder="CWE-89" pattern="CWE-\d{1,5}" title="Format: CWE-89" error={err('cwe')} />
        <TextField label="CVSS score" type="number" min={0} max={10} step={0.1} value={f.cvss_score} onChange={set('cvss_score')} error={err('cvss_score')} hint="Leave empty to compute it from the vector." />
        <TextField label="CVSS 3.x vector" value={f.cvss_vector} onChange={set('cvss_vector')} placeholder="CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H" pattern={CVSS_PATTERN} title="A CVSS 3.0 or 3.1 base vector" error={err('cvss_vector')} />
      </div>
      <TextArea label="Description" rows={4} value={f.description} onChange={set('description')} error={err('description')} hint="Markdown is supported in reports. Raw HTML is never rendered." />
      <TextArea label="Impact" rows={3} value={f.impact} onChange={set('impact')} error={err('impact')} />
      <TextArea label="Reproduction steps" rows={4} value={f.reproduction_steps} onChange={set('reproduction_steps')} error={err('reproduction_steps')} />
      <TextArea label="References (one per line)" rows={3} value={f.references} onChange={set('references')} error={err('references')} />
      <fieldset className="fieldset">
        <legend>Affected assets</legend>
        {assets.isLoading ? <Spinner /> : <CheckList label="Affected assets" items={assets.data?.items ?? []} selected={assetIds} onChange={setAssetIds} empty="No assets in this assessment yet. Create assets first, or link them later." render={a => <>{a.name} <small className="muted-text">{humanize(a.asset_type)}</small></>} />}
        {(assets.data?.total ?? 0) > 200 && <p className="muted-text">Only the first 200 assets are listed. Link others from the knowledge graph.</p>}
      </fieldset>
      <fieldset className="fieldset">
        <legend>Affected services</legend>
        {services.isLoading ? <Spinner /> : <CheckList label="Affected services" items={services.data?.items ?? []} selected={serviceIds} onChange={setServiceIds} empty="No services recorded yet." render={s => <>{assetName.get(s.asset_id) ?? 'asset'} <span className="muted-text">:{s.port}/{s.protocol}</span> {s.name}</>} />}
      </fieldset>
    </FormModal>
  )
}

// ------------------------------------------------------------------ remediation
export function RemediationFormModal({ findingId, remediation, onClose, onSaved }: ModalProps & { findingId: string; remediation?: Remediation }) {
  const toast = useToast()
  const [f, setF] = useState({ title: remediation?.title ?? '', description: remediation?.description ?? '', priority: remediation?.priority ?? 'short_term', status: remediation?.status ?? 'open' })
  const m = useMutate((body: Record<string, unknown>) => remediation ? api.patch<Remediation>(`/remediations/${remediation.id}`, body) : api.post<Remediation>('/remediations', { ...body, finding_id: findingId }))
  const err = fieldErrorLookup(m.error)
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF(s => ({ ...s, [k]: e.target.value }))
  return (
    <FormModal title={remediation ? 'Edit remediation' : 'Add remediation'} eyebrow="REMEDIATION" onClose={onClose} pending={m.isPending} error={m.error} submitLabel={remediation ? 'Save changes' : 'Add remediation'}
      onSubmit={() => m.mutate(f, { onSuccess: s => { toast(remediation ? 'Remediation updated.' : 'Remediation added.'); onSaved?.(s); onClose() } })}>
      <TextField label="Recommendation" required maxLength={255} value={f.title} onChange={set('title')} error={err('title')} data-autofocus />
      <div className="form-row">
        <SelectField label="Priority" value={f.priority} onChange={set('priority')} options={opts(PRIORITIES)} error={err('priority')} />
        <SelectField label="Status" value={f.status} onChange={set('status')} options={opts(REMEDIATION_STATUSES)} error={err('status')} />
      </div>
      <TextArea label="Details" rows={5} value={f.description} onChange={set('description')} error={err('description')} />
    </FormModal>
  )
}

// ------------------------------------------------------------------ notes
type RefTarget = { type: EdgeNodeType; id: string; label: string }
const REF_TYPES: { value: EdgeNodeType; label: string; path: string }[] = [
  { value: 'asset', label: 'Asset', path: '/assets' }, { value: 'service', label: 'Service', path: '/services' },
  { value: 'finding', label: 'Finding', path: '/findings' }, { value: 'evidence', label: 'Evidence', path: '/evidence' },
  { value: 'remediation', label: 'Remediation', path: '/remediations' },
]

function ReferencePicker({ assessmentId, value, onChange }: { assessmentId: string; value: RefTarget[]; onChange: (v: RefTarget[]) => void }) {
  const [type, setType] = useState<EdgeNodeType>('finding')
  const info = REF_TYPES.find(t => t.value === type)!
  const list = useGet<Page<PickRecord>>(info.path, { assessment_id: assessmentId, page_size: 100 })
  const label = (x: PickRecord): string => type === 'finding' ? `${x.display_id} ${x.title}` : type === 'evidence' ? (x.filename ?? '') : type === 'service' ? `${x.name} :${x.port}/${x.protocol}` : (x.name ?? x.title ?? '')
  const options = (list.data?.items ?? []).filter(x => !value.some(v => v.id === x.id)).map(x => ({ value: x.id as string, label: label(x) }))
  const [pick, setPick] = useState('')
  const add = () => {
    const o = options.find(x => x.value === pick)
    if (o) { onChange([...value, { type, id: o.value, label: o.label }]); setPick('') }
  }
  return (
    <fieldset className="fieldset">
      <legend>References</legend>
      {value.length > 0 && (
        <ul className="chip-list">
          {value.map(r => (
            <li key={`${r.type}:${r.id}`} className="chip"><span className="chip-type">{humanize(r.type)}</span>{r.label}
              <button type="button" aria-label={`Remove reference to ${r.label}`} onClick={() => onChange(value.filter(x => x !== r))}><X size={13} /></button>
            </li>
          ))}
        </ul>
      )}
      <div className="reference-add">
        <SelectField label="Type" value={type} onChange={e => { setType(e.target.value as EdgeNodeType); setPick('') }} options={REF_TYPES.map(t => ({ value: t.value, label: t.label }))} />
        <SelectField label="Record" value={pick} onChange={e => setPick(e.target.value)} options={options} placeholder={list.isLoading ? 'Loading…' : options.length ? 'Choose a record' : 'Nothing to add'} />
        <Button onClick={add} disabled={!pick}>Add</Button>
      </div>
      {list.error && <FormError error={list.error} />}
    </fieldset>
  )
}

export function NoteFormModal({ assessmentId, note, onClose, onSaved }: ModalProps & { assessmentId: string; note?: Note }) {
  const toast = useToast()
  const [f, setF] = useState({ title: note?.title ?? '', content: note?.content ?? '' })
  const [refs, setRefs] = useState<RefTarget[]>((note?.references ?? []).map(r => ({ type: r.type as EdgeNodeType, id: r.id, label: r.label })))
  const [showHistory, setShowHistory] = useState(false)
  const history = useGet<NoteRevision[]>(note && showHistory ? `/notes/${note.id}/history` : null)
  const m = useMutate((body: Record<string, unknown>) => note ? api.patch<Note>(`/notes/${note.id}`, body) : api.post<Note>('/notes', { ...body, assessment_id: assessmentId }))
  const err = fieldErrorLookup(m.error)
  return (
    <FormModal title={note ? 'Edit note' : 'New note'} eyebrow="NOTE" size="lg" onClose={onClose} pending={m.isPending} error={m.error} submitLabel={note ? 'Save note' : 'Create note'}
      extraFooter={note && note.revision_count > 0 ? <Button variant="ghost" onClick={() => setShowHistory(s => !s)} className="foot-left">{showHistory ? 'Hide' : 'Show'} history ({note.revision_count})</Button> : null}
      onSubmit={() => m.mutate({ title: f.title, content: f.content, references: refs.map(r => ({ type: r.type, id: r.id })) }, { onSuccess: s => { toast(note ? 'Note saved.' : 'Note created.'); onSaved?.(s); onClose() } })}>
      <TextField label="Title" required maxLength={255} value={f.title} onChange={e => setF(s => ({ ...s, title: e.target.value }))} error={err('title')} data-autofocus />
      <TextArea label="Content" rows={9} value={f.content} onChange={e => setF(s => ({ ...s, content: e.target.value }))} error={err('content')} />
      <ReferencePicker assessmentId={assessmentId} value={refs} onChange={setRefs} />
      {showHistory && (
        <div className="history">
          <h4>Previous versions</h4>
          {history.isLoading ? <Spinner /> : history.error ? <FormError error={history.error} /> : (history.data ?? []).map(r => (
            <details key={r.id}><summary>Version {r.revision} · {new Date(r.created_at).toLocaleString()} · {r.title}</summary><pre className="plain-pre">{r.content || '(empty)'}</pre></details>
          ))}
        </div>
      )}
    </FormModal>
  )
}

// ------------------------------------------------------------------ evidence
export function EvidenceUploadModal({ assessmentId, defaultFindingId, defaultAssetId, onClose, onSaved }: ModalProps & { assessmentId: string; defaultFindingId?: string; defaultAssetId?: string }) {
  const toast = useToast()
  const findings = useGet<Page<Finding>>('/findings', { assessment_id: assessmentId, page_size: 200, sort: 'number', order: 'asc' })
  const assets = useGet<Page<Asset>>('/assets', { assessment_id: assessmentId, page_size: 200, sort: 'name', order: 'asc' })
  const [file, setFile] = useState<File | null>(null)
  const [description, setDescription] = useState('')
  const [collected, setCollected] = useState(isoToLocal(new Date().toISOString()))
  const [findingIds, setFindingIds] = useState<string[]>(defaultFindingId ? [defaultFindingId] : [])
  const [assetIds, setAssetIds] = useState<string[]>(defaultAssetId ? [defaultAssetId] : [])
  const [progress, setProgress] = useState(0)
  const [drag, setDrag] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const abort = useRef<AbortController | null>(null)
  const [localError, setLocalError] = useState<string | null>(null)
  const m = useMutate(async () => {
    abort.current = new AbortController()
    const form = new FormData()
    form.append('assessment_id', assessmentId)
    form.append('file', file as File)
    form.append('description', description)
    if (collected) form.append('collected_at', localToIso(collected) as string)
    findingIds.forEach(id => form.append('finding_ids', id))
    assetIds.forEach(id => form.append('asset_ids', id))
    return api.upload<Evidence>('/evidence', form, setProgress, abort.current.signal)
  })
  const err = fieldErrorLookup(m.error)
  const MAX_MB = 25
  const pickFile = (picked: File | undefined) => {
    setLocalError(null)
    if (!picked) return
    if (picked.size > MAX_MB * 1024 * 1024) { setLocalError(`That file is ${formatBytes(picked.size)}. The default server limit is ${MAX_MB} MB.`); return }
    setFile(picked)
  }
  const submit = () => {
    if (!file) { setLocalError('Choose a file to upload.'); return }
    setProgress(0)
    m.mutate(undefined, { onSuccess: saved => { toast(`Uploaded ${saved.filename}.`); onSaved?.(saved); onClose() } })
  }
  const cancel = () => { if (m.isPending) abort.current?.abort(); else onClose() }
  return (
    <Modal title="Upload evidence" eyebrow="EVIDENCE" onClose={cancel} size="lg" busy={false}>
      <form onSubmit={e => { e.preventDefault(); if (!m.isPending) submit() }}>
        <div className={`dropzone ${drag ? 'drag' : ''}`} onDragOver={e => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)}
          onDrop={e => { e.preventDefault(); setDrag(false); pickFile(e.dataTransfer.files[0]) }}>
          <Paperclip size={20} aria-hidden />
          {file ? <div><strong>{file.name}</strong><div className="muted-text">{formatBytes(file.size)}</div></div> : <div><strong>Drop a file here</strong><div className="muted-text">PNG, JPEG, PDF, or a text, log or code file</div></div>}
          <Button onClick={() => input.current?.click()} disabled={m.isPending}>{file ? 'Choose another' : 'Browse files'}</Button>
          <input ref={input} type="file" hidden aria-label="Evidence file" data-autofocus onChange={e => pickFile(e.target.files?.[0])}
            accept=".png,.jpg,.jpeg,.pdf,.txt,.log,.md,.csv,.json,.xml,.yaml,.yml,.html,.sql,.sh,.py,.js,.ts,.php,.req,.resp,.http,.nmap,.gnmap,.conf,.ini,.out" />
        </div>
        {(localError || err('file')) && <div className="field-error" role="alert">{localError ?? err('file')}</div>}
        {m.isPending && <div className="progress-wrap" role="progressbar" aria-valuenow={progress} aria-valuemin={0} aria-valuemax={100} aria-label="Upload progress"><div className="progress-bar" style={{ width: `${progress}%` }} /><span>{progress < 100 ? `Uploading… ${progress}%` : 'Processing…'}</span></div>}
        <TextArea label="Description" rows={3} value={description} onChange={e => setDescription(e.target.value)} error={err('description')} hint="What does this show? How was it collected?" />
        <TextField label="Collected at" type="datetime-local" value={collected} onChange={e => setCollected(e.target.value)} error={err('collected_at')} />
        <fieldset className="fieldset"><legend>Supports findings</legend>
          {findings.isLoading ? <Spinner /> : <CheckList label="Findings" items={findings.data?.items ?? []} selected={findingIds} onChange={setFindingIds} empty="No findings yet. You can link evidence later." render={x => <>{x.display_id} {x.title}</>} />}
        </fieldset>
        <fieldset className="fieldset"><legend>Captured from assets</legend>
          {assets.isLoading ? <Spinner /> : <CheckList label="Assets" items={assets.data?.items ?? []} selected={assetIds} onChange={setAssetIds} empty="No assets yet." render={x => x.name} />}
        </fieldset>
        <FormError error={m.error} />
        <div className="modal-foot inline">
          <Button onClick={cancel}>{m.isPending ? 'Cancel upload' : 'Cancel'}</Button>
          <Button type="submit" variant="primary" loading={m.isPending}>Upload</Button>
        </div>
      </form>
    </Modal>
  )
}

export function EvidenceEditModal({ evidence, onClose, onSaved }: ModalProps & { evidence: Evidence }) {
  const toast = useToast()
  const [filename, setFilename] = useState(evidence.filename)
  const [description, setDescription] = useState(evidence.description)
  const [collected, setCollected] = useState(isoToLocal(evidence.collected_at))
  const m = useMutate((body: Record<string, unknown>) => api.patch<Evidence>(`/evidence/${evidence.id}`, body))
  const err = fieldErrorLookup(m.error)
  return (
    <FormModal title="Edit evidence details" eyebrow="EVIDENCE" onClose={onClose} pending={m.isPending} error={m.error} submitLabel="Save changes"
      onSubmit={() => m.mutate({ filename, description, collected_at: localToIso(collected) }, { onSuccess: s => { toast('Evidence updated.'); onSaved?.(s); onClose() } })}>
      <TextField label="File name" required value={filename} onChange={e => setFilename(e.target.value)} error={err('filename')} hint="The extension cannot be changed." data-autofocus />
      <TextArea label="Description" rows={4} value={description} onChange={e => setDescription(e.target.value)} error={err('description')} />
      <TextField label="Collected at" type="datetime-local" value={collected} onChange={e => setCollected(e.target.value)} error={err('collected_at')} />
    </FormModal>
  )
}

// ------------------------------------------------------------------ report
export function ReportCreateModal({ assessmentId, defaultAuthor, onClose, onSaved }: ModalProps & { assessmentId: string; defaultAuthor: string }) {
  const toast = useToast()
  const [f, setF] = useState({ title: '', template: 'standard', author: defaultAuthor })
  const m = useMutate((body: Record<string, unknown>) => api.post<Report>('/reports', { ...body, assessment_id: assessmentId }))
  const err = fieldErrorLookup(m.error)
  return (
    <FormModal title="New report" eyebrow="REPORT" onClose={onClose} pending={m.isPending} error={m.error} submitLabel="Create report"
      onSubmit={() => m.mutate(f, { onSuccess: s => { toast('Report created. Review the selection before exporting.'); onSaved?.(s); onClose() } })}>
      <TextField label="Title" required maxLength={255} value={f.title} onChange={e => setF(s => ({ ...s, title: e.target.value }))} error={err('title')} data-autofocus />
      <fieldset className="fieldset"><legend>Template</legend>
        {TEMPLATES.map(t => (
          <label key={t.value} className={`radio-card ${f.template === t.value ? 'selected' : ''}`}>
            <input type="radio" name="template" value={t.value} checked={f.template === t.value} onChange={() => setF(s => ({ ...s, template: t.value }))} />
            <span><strong>{t.label}</strong><small>{t.description}</small></span>
          </label>
        ))}
      </fieldset>
      <TextField label="Author" maxLength={120} value={f.author} onChange={e => setF(s => ({ ...s, author: e.target.value }))} error={err('author')} />
      <p className="muted-text">Findings, assets, evidence and remediation are pre-selected from the assessment (false positives excluded). You can change the selection next.</p>
    </FormModal>
  )
}

export { REPORT_STATUSES }
export type { Severity }
export { ApiError }
