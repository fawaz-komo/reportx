import { useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { api, ApiError } from '../api/client'
import type { ScannerImportResult } from '../api/types'
import { useToast } from './toast'
import { Modal } from './Modal'
import { Button, FormError, SelectField, SeverityBadge } from './ui'

const MAX_MB = 25
const TOOLS = [
  { value: 'auto', label: 'Detect automatically' },
  { value: 'nessus', label: 'Nessus (.nessus)' },
  { value: 'burp', label: 'Burp Suite (XML)' },
  { value: 'zap', label: 'OWASP ZAP (XML or JSON)' },
  { value: 'nuclei', label: 'Nuclei (JSON / JSONL)' },
]

/** Two steps: preview (nothing is saved), then confirm. The chosen file stays in memory between the steps. */
export function ScannerImportModal({ assessmentId, onClose }: { assessmentId: string; onClose: () => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [file, setFile] = useState<File | null>(null)
  const [tool, setTool] = useState('auto')
  const [info, setInfo] = useState(false)
  const [preview, setPreview] = useState<ScannerImportResult | null>(null)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const abort = useRef<AbortController | null>(null)

  const send = async (dryRun: boolean) => {
    if (!file) { setError(new ApiError(0, 'no_file', 'Choose a scan file first.')); return }
    if (file.size > MAX_MB * 1024 * 1024) { setError(new ApiError(0, 'too_large', `The file is larger than ${MAX_MB} MB. Filter or split the export.`)); return }
    const form = new FormData()
    form.append('assessment_id', assessmentId)
    form.append('tool', tool)
    form.append('file', file)
    setPending(true); setError(null)
    abort.current = new AbortController()
    try {
      const out = await api.upload<ScannerImportResult>(`/imports/scanner?dry_run=${dryRun}&include_informational=${info}`, form, undefined, abort.current.signal)
      if (dryRun) setPreview(out)
      else {
        void qc.invalidateQueries({ queryKey: ['api'] })
        toast(`Imported ${out.counts.findings_new} new finding(s) from ${out.tool_label}. They are marked Needs review.`)
        onClose()
      }
    } catch (e) { setError(e instanceof ApiError ? e : new ApiError(0, 'unknown', 'Unexpected error.')) }
    finally { setPending(false) }
  }

  const c = preview?.counts
  const nothing = !!c && c.findings_new + c.links_new === 0
  return (
    <Modal title="Import scan results" eyebrow="IMPORT" size="xl" onClose={onClose} busy={pending}
      footer={<>
        <Button onClick={onClose} disabled={pending}>Cancel</Button>
        {preview && <Button onClick={() => { setPreview(null); setError(null) }} disabled={pending}>Back</Button>}
        {!preview
          ? <Button variant="primary" loading={pending} onClick={() => void send(true)}>Preview import</Button>
          : <Button variant="primary" loading={pending} disabled={nothing} onClick={() => void send(false)}>Import now</Button>}
      </>}>
      {!preview ? (
        <>
          <p className="hint">Upload an export from Nessus, Burp Suite, OWASP ZAP or Nuclei. You will see what would change before anything is saved. One finding is created per scanner rule and linked to every host or site where it appeared. Findings are marked <strong>Needs review</strong>, because scanners produce false positives. Unknown hosts are added as <strong>Discovered</strong>, so a scan never widens your scope. Raw requests, responses and plugin output are not imported; attach curated evidence yourself.</p>
          <SelectField label="Scanner" value={tool} onChange={e => { setTool(e.target.value); setError(null) }} options={TOOLS} />
          <label className="field"><span className="field-label">Scan file</span>
            <input type="file" accept=".nessus,.xml,.json,.jsonl,.txt,text/xml,application/xml,application/json" data-autofocus onChange={e => { setFile(e.target.files?.[0] ?? null); setError(null) }} />
          </label>
          <label className="check-row"><input type="checkbox" checked={info} onChange={e => setInfo(e.target.checked)} /> Include informational results <span className="hint">(usually most of a scan; off by default)</span></label>
        </>
      ) : (
        <div aria-live="polite">
          <p><strong>{preview.tool_label}</strong>: <strong>{c!.findings_new}</strong> new finding(s), <strong>{c!.findings_existing}</strong> already imported. <strong>{c!.assets_new}</strong> new asset(s), <strong>{c!.services_new}</strong> new service(s), <strong>{c!.links_new}</strong> new link(s), <strong>{c!.remediations_new}</strong> suggested fix(es).
            {c!.skipped_informational > 0 && <> Skipped {c!.skipped_informational} informational result(s).</>}
            {c!.skipped_targets > 0 && <> Skipped {c!.skipped_targets} location(s) over the size limits.</>}</p>
          {nothing && <p className="hint">Everything in this file was already imported. Nothing would change.</p>}
          <div className="table-wrap" style={{ maxHeight: 340, overflow: 'auto' }}>
            <table className="data-table">
              <thead><tr><th>Severity</th><th>Finding</th><th>Status</th><th>Where</th></tr></thead>
              <tbody>{preview.issues.map(i => (
                <tr key={i.rule_id}>
                  <td><SeverityBadge value={i.severity} /></td>
                  <td style={{ whiteSpace: 'normal', minWidth: 240 }}>{i.title}</td>
                  <td>{i.action === 'new' ? 'New' : `Existing (+${i.links_new} link${i.links_new === 1 ? '' : 's'})`}</td>
                  <td style={{ whiteSpace: 'normal' }}>{i.sample_targets.join(', ')}{i.targets_total > i.sample_targets.length ? ` and ${i.targets_total - i.sample_targets.length} more` : ''}</td>
                </tr>))}</tbody>
            </table>
          </div>
          {preview.issues_truncated && <p className="hint">Showing the first {preview.issues_listed} findings. The counts above cover the whole file.</p>}
        </div>
      )}
      <FormError error={error} />
    </Modal>
  )
}
