import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ArrowLeft, Download, Save, Trash2 } from 'lucide-react'
import { api, saveBlob } from '../api/client'
import { useGet, useMutate } from '../api/hooks'
import type { Asset, Evidence, Finding, Page, Remediation, Report, ReportPreview } from '../api/types'
import { useActiveAssessment } from '../auth/ActiveAssessment'
import { useToast } from '../components/toast'
import { Button, Card, CheckList, ConfirmDialog, ErrorState, FormError, PageHeading, SelectField, SeverityBadge, Spinner, Tabs, TextArea, TextField } from '../components/ui'
import { fieldErrorLookup } from '../lib/forms'
import { humanize, REPORT_STATUSES, TEMPLATES } from '../lib/format'

type Tab = 'content' | 'selection' | 'preview' | 'markdown'

export default function ReportDetailPage() {
  const { id = '' } = useParams()
  const q = useGet<Report>(`/reports/${id}`)
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorState error={q.error} onRetry={() => void q.refetch()} />
  return <Builder key={q.data!.id} report={q.data!} />
}

function Builder({ report }: { report: Report }) {
  const toast = useToast()
  const navigate = useNavigate()
  const { assessments, select } = useActiveAssessment()
  const readOnly = assessments.find(a => a.id === report.assessment_id)?.is_archived ?? false
  const aid = report.assessment_id
  const [tab, setTab] = useState<Tab>('content')
  const [draft, setDraft] = useState(report)
  const [deleting, setDeleting] = useState(false)
  const [exportErr, setExportErr] = useState<unknown>(null)
  const findings = useGet<Page<Finding>>('/findings', { assessment_id: aid, page_size: 200, sort: 'severity', order: 'asc' })
  const assets = useGet<Page<Asset>>('/assets', { assessment_id: aid, page_size: 200, sort: 'name', order: 'asc' })
  const evidence = useGet<Page<Evidence>>('/evidence', { assessment_id: aid, page_size: 200, sort: 'filename', order: 'asc' })
  const rems = useGet<Page<Remediation>>('/remediations', { assessment_id: aid, page_size: 200 })
  const preview = useGet<ReportPreview>(tab === 'preview' || tab === 'markdown' ? `/reports/${report.id}/preview` : null)
  const save = useMutate((body: Record<string, unknown>) => api.patch<Report>(`/reports/${report.id}`, body))
  const del = useMutate(() => api.del(`/reports/${report.id}`))
  const err = fieldErrorLookup(save.error)

  // The server copy changes after a save or when linked records are deleted; adopt it unless the person has unsaved edits.
  const dirty = useMemo(() => JSON.stringify(strip(draft)) !== JSON.stringify(strip(report)), [draft, report])
  useEffect(() => { if (!dirty) setDraft(report) }, [report]) // eslint-disable-line react-hooks/exhaustive-deps

  const set = <K extends keyof Report>(k: K, v: Report[K]) => setDraft(d => ({ ...d, [k]: v }))
  const submit = () => save.mutate({
    title: draft.title, template: draft.template, status: draft.status, author: draft.author, executive_summary: draft.executive_summary,
    methodology: draft.methodology, finding_ids: draft.finding_ids, asset_ids: draft.asset_ids, evidence_ids: draft.evidence_ids, remediation_ids: draft.remediation_ids,
  }, { onSuccess: () => toast('Report saved.') })
  const exportAs = async (format: 'markdown' | 'html' | 'pdf') => {
    setExportErr(null)
    try {
      const { blob, filename } = await api.blob(`/reports/${report.id}/export`, { format })
      saveBlob(blob, filename ?? `report.${format === 'html' ? 'html' : format === 'pdf' ? 'pdf' : 'md'}`)
    } catch (e) { setExportErr(e) }
  }
  const findingLabel = (f: Finding) => <><SeverityBadge value={f.severity} /> {f.display_id} {f.title}</>
  return (
    <section className="page-section">
      <Link to="/reports" className="back-link" onClick={() => select(aid)}><ArrowLeft size={14} /> Reports</Link>
      <PageHeading eyebrow="REPORT BUILDER" title={report.title} description={`${TEMPLATES.find(t => t.value === report.template)?.label} · exports always use the last saved version`}
        actions={<>
          <Button onClick={() => void exportAs('markdown')} disabled={dirty}><Download size={14} /> Markdown</Button>
          <Button onClick={() => void exportAs('html')} disabled={dirty}><Download size={14} /> HTML</Button>
          <Button onClick={() => void exportAs('pdf')} disabled={dirty}><Download size={14} /> PDF</Button>
          <Button variant="primary" loading={save.isPending} disabled={readOnly || !dirty} onClick={submit}><Save size={14} /> {dirty ? 'Save changes' : 'Saved'}</Button>
          <Button variant="danger" disabled={readOnly} onClick={() => setDeleting(true)}><Trash2 size={14} /></Button>
        </>} />
      {dirty && <div className="banner-unsaved" role="status">You have unsaved changes. Save to update the preview and enable export.</div>}
      <FormError error={save.error} />
      <FormError error={exportErr} />
      <Tabs label="Report sections" value={tab} onChange={setTab} tabs={[{ id: 'content', label: 'Content' }, { id: 'selection', label: 'What to include', count: draft.finding_ids.length }, { id: 'preview', label: 'Preview' }, { id: 'markdown', label: 'Markdown source' }]} />
      {tab === 'content' && (
        <Card>
          <div className="form-grid">
            <TextField label="Title" required value={draft.title} onChange={e => set('title', e.target.value)} error={err('title')} disabled={readOnly} />
            <TextField label="Author" value={draft.author} onChange={e => set('author', e.target.value)} error={err('author')} disabled={readOnly} />
            <SelectField label="Template" value={draft.template} onChange={e => set('template', e.target.value as Report['template'])} options={TEMPLATES.map(t => ({ value: t.value, label: t.label }))} disabled={readOnly} />
            <SelectField label="Status" value={draft.status} onChange={e => set('status', e.target.value as Report['status'])} options={REPORT_STATUSES.map(s => ({ value: s, label: humanize(s) }))} disabled={readOnly} />
          </div>
          <TextArea label="Executive summary" rows={7} value={draft.executive_summary} onChange={e => set('executive_summary', e.target.value)} error={err('executive_summary')} disabled={readOnly} hint="Written by you. ReportX does not generate this text. Markdown is supported; raw HTML is escaped." />
          <TextArea label="Methodology" rows={6} value={draft.methodology} onChange={e => set('methodology', e.target.value)} error={err('methodology')} disabled={readOnly} hint="Leave empty to use the default methodology paragraph." />
        </Card>
      )}
      {tab === 'selection' && (
        <div className="selection-grid">
          <Card title="Findings" subtitle="Included in the risk summary and findings sections">{findings.isLoading ? <Spinner /> : <CheckList label="Findings" items={findings.data?.items ?? []} selected={draft.finding_ids} onChange={v => set('finding_ids', v)} empty="No findings in this assessment." render={findingLabel} />}</Card>
          <Card title="Assets" subtitle="Listed in the scope section">{assets.isLoading ? <Spinner /> : <CheckList label="Assets" items={assets.data?.items ?? []} selected={draft.asset_ids} onChange={v => set('asset_ids', v)} empty="No assets in this assessment." render={a => a.name} />}</Card>
          <Card title="Evidence references" subtitle="Cited under findings and in the evidence index">{evidence.isLoading ? <Spinner /> : <CheckList label="Evidence" items={evidence.data?.items ?? []} selected={draft.evidence_ids} onChange={v => set('evidence_ids', v)} empty="No evidence in this assessment." render={e => e.filename} />}</Card>
          <Card title="Remediation recommendations" subtitle="Shown under findings and in the remediation summary">{rems.isLoading ? <Spinner /> : <CheckList label="Remediation" items={rems.data?.items ?? []} selected={draft.remediation_ids} onChange={v => set('remediation_ids', v)} empty="No remediation recorded." render={r => r.title} />}</Card>
        </div>
      )}
      {(tab === 'preview' || tab === 'markdown') && (
        preview.isLoading ? <Spinner /> : preview.error ? <ErrorState error={preview.error} onRetry={() => void preview.refetch()} /> : (
          <Card title={tab === 'preview' ? 'Report preview' : 'Markdown source'} subtitle={dirty ? 'Showing the last saved version. Save to see your edits.' : `Rendered from saved data · ${preview.data!.stats.findings} findings, ${preview.data!.stats.evidence} evidence items`}>
            {tab === 'preview'
              // sandbox="" disables scripts, forms, popups and same-origin access for the rendered report.
              ? <iframe className="report-frame" title="Report preview" sandbox="" srcDoc={preview.data!.html} />
              : <pre className="markdown-source" tabIndex={0}>{preview.data!.markdown}</pre>}
          </Card>
        )
      )}
      {deleting && <ConfirmDialog title="Delete this report?" pending={del.isPending} error={del.error} onCancel={() => setDeleting(false)}
        onConfirm={() => del.mutate(undefined, { onSuccess: () => { toast('Report deleted.'); navigate('/reports') } })}><p>Delete the report definition “{report.title}”? Your findings and evidence are not affected.</p></ConfirmDialog>}
    </section>
  )
}

function strip(r: Report) {
  const { title, template, status, author, executive_summary, methodology } = r
  return { title, template, status, author, executive_summary, methodology, f: [...r.finding_ids].sort(), a: [...r.asset_ids].sort(), e: [...r.evidence_ids].sort(), m: [...r.remediation_ids].sort() }
}
