import type { AssessmentStatus, AssetStatus, AssetType, Confidence, FindingStatus, Likelihood, NodeType, Protocol, RelationType, RemediationPriority, RemediationStatus, ReportStatus, ReportTemplate, Severity } from '../api/types'

export const humanize = (v: string | null | undefined): string => (v ? v.replace(/_/g, ' ').replace(/^./, c => c.toUpperCase()) : '')

export const SEVERITIES: Severity[] = ['critical', 'high', 'medium', 'low', 'informational']
export const FINDING_STATUSES: FindingStatus[] = ['draft', 'needs_review', 'confirmed', 'remediated', 'false_positive']
export const LIKELIHOODS: Likelihood[] = ['low', 'medium', 'high']
export const ASSESSMENT_STATUSES: AssessmentStatus[] = ['planning', 'active', 'review', 'completed']
export const ASSET_TYPES: AssetType[] = ['host', 'domain', 'ip_address', 'web_application', 'api', 'network_device', 'cloud_resource', 'other']
export const ASSET_STATUSES: AssetStatus[] = ['in_scope', 'out_of_scope', 'discovered', 'needs_review']
export const PROTOCOLS: Protocol[] = ['tcp', 'udp', 'sctp']
export const PRIORITIES: RemediationPriority[] = ['immediate', 'short_term', 'long_term']
export const REMEDIATION_STATUSES: RemediationStatus[] = ['open', 'in_progress', 'implemented', 'verified']
export const TEMPLATES: { value: ReportTemplate; label: string; description: string }[] = [
  { value: 'standard', label: 'Penetration test report', description: 'Executive summary, scope, methodology, findings and remediation.' },
  { value: 'technical', label: 'Technical findings report', description: 'Adds reproduction steps, CVSS vectors and an asset and service appendix.' },
  { value: 'retest', label: 'Retest summary', description: 'Tracks remediation verification and residual risk.' },
]
export const REPORT_STATUSES: ReportStatus[] = ['draft', 'final']
export const NODE_TYPES: NodeType[] = ['assessment', 'asset', 'service', 'finding', 'evidence', 'note', 'remediation']
export const CONFIDENCES: Confidence[] = ['confirmed', 'inferred', 'unverified']
export const RELATIONS: RelationType[] = ['affects', 'supports', 'references', 'captured_from', 'related_to', 'leads_to', 'contains', 'exposes', 'has_remediation']

export const CONFIDENCE_HELP: Record<Confidence, string> = {
  confirmed: 'Verified by the tester (for example reproduced or directly observed).',
  inferred: 'Reasoned from other findings but not directly verified.',
  unverified: 'Reported or suspected. Needs validation before it is relied on.',
}

export const RELATION_LABEL: Record<RelationType, string> = {
  affects: 'affects', supports: 'supports', references: 'references', captured_from: 'captured from',
  related_to: 'related to', leads_to: 'leads to', contains: 'contains', exposes: 'exposes', has_remediation: 'has remediation',
}

export const NODE_LABEL: Record<NodeType, string> = {
  assessment: 'Assessment', asset: 'Asset', service: 'Service', finding: 'Finding', evidence: 'Evidence', note: 'Note', remediation: 'Remediation',
}

export function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`
  if (n < 1024 ** 2) return `${(n / 1024).toFixed(1)} KB`
  if (n < 1024 ** 3) return `${(n / 1024 ** 2).toFixed(1)} MB`
  return `${(n / 1024 ** 3).toFixed(2)} GB`
}

export function formatDate(iso: string | null | undefined, withTime = false): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return '—'
  return d.toLocaleString(undefined, withTime
    ? { year: 'numeric', month: 'short', day: '2-digit', hour: '2-digit', minute: '2-digit' }
    : { year: 'numeric', month: 'short', day: '2-digit' })
}

export function timeAgo(iso: string, now = Date.now()): string {
  const s = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000))
  if (s < 60) return 'just now'
  const m = Math.round(s / 60)
  if (m < 60) return `${m} min ago`
  const h = Math.round(m / 60)
  if (h < 24) return `${h} h ago`
  const d = Math.round(h / 24)
  if (d < 30) return `${d} d ago`
  return formatDate(iso)
}

/** Convert a datetime-local input value to ISO (UTC), or null if empty. */
export function localToIso(v: string): string | null { return v ? new Date(v).toISOString() : null }
/** Convert an ISO string to a datetime-local input value in the browser's time zone. */
export function isoToLocal(iso: string | null): string {
  if (!iso) return ''
  const d = new Date(iso)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

export function greeting(now = new Date()): string {
  const h = now.getHours()
  return h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening'
}

export const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`
