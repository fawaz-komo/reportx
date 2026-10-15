import { useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { api, ApiError } from '../api/client'
import type { NmapImportResult } from '../api/types'
import { useToast } from './toast'
import { Modal } from './Modal'
import { Button, FormError } from './ui'

const MAX_MB = 10

/** Two steps: preview (nothing is saved) and then confirm. The chosen file stays in memory between steps. */
export function NmapImportModal({ assessmentId, onClose }: { assessmentId: string; onClose: () => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState<NmapImportResult | null>(null)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const abort = useRef<AbortController | null>(null)

  const send = async (dryRun: boolean) => {
    if (!file) { setError(new ApiError(0, 'no_file', 'Choose an Nmap XML file first.')); return }
    if (file.size > MAX_MB * 1024 * 1024) { setError(new ApiError(0, 'too_large', `The file is larger than ${MAX_MB} MB. Split the scan.`)); return }
    const form = new FormData()
    form.append('assessment_id', assessmentId)
    form.append('file', file)
    setPending(true); setError(null)
    abort.current = new AbortController()
    try {
      const out = await api.upload<NmapImportResult>(`/imports/nmap?dry_run=${dryRun}`, form, undefined, abort.current.signal)
      if (dryRun) setPreview(out)
      else {
        void qc.invalidateQueries({ queryKey: ['api'] })
        toast(`Imported ${out.counts.hosts_new} new host(s) and ${out.counts.services_new} new service(s).`)
        onClose()
      }
    } catch (e) { setError(e instanceof ApiError ? e : new ApiError(0, 'unknown', 'Unexpected error.')) }
    finally { setPending(false) }
  }

  const c = preview?.counts
  const nothing = !!c && c.hosts_new + c.services_new + c.services_updated === 0
  return (
    <Modal title="Import Nmap scan" eyebrow="IMPORT" size="lg" onClose={onClose} busy={pending}
      footer={<>
        <Button onClick={onClose} disabled={pending}>Cancel</Button>
        {!preview
          ? <Button variant="primary" loading={pending} onClick={() => void send(true)}>Preview import</Button>
          : <Button variant="primary" loading={pending} disabled={nothing} onClick={() => void send(false)}>Import now</Button>}
      </>}>
      {!preview ? (
        <>
          <p className="hint">Upload XML produced with <code>nmap -oX scan.xml</code>. You will see what would change before anything is saved. Hosts are added with the status <strong>Discovered</strong>, so a scan never widens your scope by itself. Existing assets keep their type, status and notes. Only open ports are imported and no findings are created.</p>
          <label className="field"><span className="field-label">Nmap XML file</span>
            <input type="file" accept=".xml,text/xml,application/xml" data-autofocus onChange={e => { setFile(e.target.files?.[0] ?? null); setError(null) }} />
          </label>
        </>
      ) : (
        <div aria-live="polite">
          <p><strong>{c!.hosts_new}</strong> new host(s), <strong>{c!.hosts_existing}</strong> already present. <strong>{c!.services_new}</strong> new service(s), <strong>{c!.services_updated}</strong> updated, <strong>{c!.services_unchanged}</strong> unchanged. Skipped {c!.skipped_hosts} host(s) that were down or had no IP address and {c!.skipped_ports} port(s) that were not open.</p>
          {nothing && <p className="hint">Nothing in this file would change the assessment.</p>}
          <div className="table-wrap" style={{ maxHeight: 320, overflow: 'auto' }}>
            <table className="data-table">
              <thead><tr><th>Host</th><th>Address</th><th>Status</th><th>Services</th></tr></thead>
              <tbody>{preview.hosts.map(h => (
                <tr key={`${h.name}|${h.address}`}>
                  <td>{h.name}</td><td>{h.address}</td><td>{h.action === 'new' ? 'New' : 'Existing'}</td>
                  <td>{h.ports.length ? h.ports.map(p => `${p.port}/${p.protocol} ${p.name}${p.action === 'new' ? ' (new)' : p.action === 'update' ? ' (update)' : ''}`).join(', ') : 'No open ports'}</td>
                </tr>))}</tbody>
            </table>
          </div>
          {preview.hosts_truncated && <p className="hint">Showing the first {preview.hosts_listed} hosts. The counts above cover the whole file.</p>}
        </div>
      )}
      <FormError error={error} />
    </Modal>
  )
}
