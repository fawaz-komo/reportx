// Types mirror the backend's Pydantic schemas (see backend/app/schemas).

export type Severity = 'critical' | 'high' | 'medium' | 'low' | 'informational'
export type FindingStatus = 'draft' | 'needs_review' | 'confirmed' | 'remediated' | 'false_positive'
export type Likelihood = 'low' | 'medium' | 'high'
export type AssessmentStatus = 'planning' | 'active' | 'review' | 'completed'
export type AssetType = 'host' | 'domain' | 'ip_address' | 'web_application' | 'api' | 'network_device' | 'cloud_resource' | 'other'
export type AssetStatus = 'in_scope' | 'out_of_scope' | 'discovered' | 'needs_review'
export type Protocol = 'tcp' | 'udp' | 'sctp'
export type RemediationPriority = 'immediate' | 'short_term' | 'long_term'
export type RemediationStatus = 'open' | 'in_progress' | 'implemented' | 'verified'
export type NodeType = 'assessment' | 'asset' | 'service' | 'finding' | 'evidence' | 'note' | 'remediation'
export type EdgeNodeType = Exclude<NodeType, 'assessment'>
export type RelationType = 'affects' | 'supports' | 'references' | 'captured_from' | 'related_to' | 'leads_to' | 'contains' | 'exposes' | 'has_remediation'
export type Confidence = 'confirmed' | 'inferred' | 'unverified'
export type ReportTemplate = 'standard' | 'technical' | 'retest'
export type ReportStatus = 'draft' | 'final'

/** Fields the record pickers read from list endpoints (a subset of Asset, Finding, Evidence and Service). */
export interface PickRecord { id: string; name?: string; title?: string; filename?: string; display_id?: string; port?: number; protocol?: string }

export interface Page<T> { items: T[]; total: number; page: number; page_size: number; pages: number }

export interface Preferences { page_size: 10 | 25 | 50 | 100; report_author: string }
export interface User {
  id: string; email: string; display_name: string; organization: string | null
  preferences: Preferences; created_at: string; last_login_at: string | null
  has_password: boolean
  mfa_enabled: boolean
}
export interface TokenResponse { access_token: string; token_type: 'bearer'; expires_at: string; user: User }
/** Sign-in answer when the account has two-factor authentication on: send a code to /auth/mfa/verify. */
export interface MfaChallenge { mfa_required: true; mfa_token: string; expires_at: string }
export type SignInResult = TokenResponse | MfaChallenge
export const isMfaChallenge = (r: SignInResult): r is MfaChallenge => 'mfa_required' in r && r.mfa_required === true
export interface MfaStatus { enabled: boolean; enabled_at: string | null; recovery_codes_left: number }
export interface MfaSetup { secret: string; otpauth_uri: string; qr_svg: string }

export interface NodeRef { type: NodeType; id: string; label: string; subtitle: string | null }
export interface LinkedNode extends NodeRef {
  relationship_id: string | null; relation_type: string | null; confidence: Confidence | null; direction: 'out' | 'in' | null
}

export interface AssessmentCounts { assets: number; services: number; findings: number; evidence: number; notes: number; reports: number }
export interface Assessment {
  id: string; name: string; client: string | null; scope: string; objectives: string
  start_date: string | null; end_date: string | null; status: AssessmentStatus; notes: string
  archived_at: string | null; is_archived: boolean; is_demo: boolean; created_at: string; updated_at: string
  counts: AssessmentCounts
}

export interface Service {
  id: string; asset_id: string; assessment_id: string; port: number; protocol: Protocol
  name: string; version: string | null; notes: string; created_at: string; updated_at: string
}
export interface Asset {
  id: string; assessment_id: string; name: string; asset_type: AssetType; address: string | null
  description: string; status: AssetStatus; created_at: string; updated_at: string
  service_count: number; finding_count: number
}
export interface AssetDetail extends Asset {
  services: Service[]; findings: LinkedNode[]; evidence: LinkedNode[]; notes_linked: LinkedNode[]
}

export interface Finding {
  id: string; assessment_id: string; number: number; display_id: string; title: string; description: string
  severity: Severity; status: FindingStatus; impact: string; likelihood: Likelihood | null
  reproduction_steps: string; references: string[]; cwe: string | null
  cvss_score: number | null; cvss_vector: string | null; created_at: string; updated_at: string
  evidence_count: number; remediation_count: number; affected: NodeRef[]
}
export interface Remediation {
  id: string; assessment_id: string; finding_id: string; title: string; description: string
  priority: RemediationPriority; status: RemediationStatus; created_at: string; updated_at: string
}
export interface FindingDetail extends Finding {
  remediations: Remediation[]; affected_assets: LinkedNode[]; affected_services: LinkedNode[]
  evidence: LinkedNode[]; related_findings: LinkedNode[]; notes_linked: LinkedNode[]
}

export type PreviewKind = 'image' | 'text' | 'none'
export interface Evidence {
  id: string; assessment_id: string; filename: string; description: string; collected_at: string | null
  content_type: string; size_bytes: number; sha256: string; preview: PreviewKind
  created_at: string; updated_at: string; link_count: number
}
export interface EvidenceDetail extends Evidence {
  findings: LinkedNode[]; assets: LinkedNode[]; services: LinkedNode[]; notes_linked: LinkedNode[]
}

export interface Note {
  id: string; assessment_id: string; title: string; content: string; created_at: string; updated_at: string
  revision_count: number; references: LinkedNode[]
}
export interface NoteRevision { id: string; revision: number; title: string; content: string; created_at: string }

export interface GraphNode {
  id: string; type: NodeType; ref_id: string; label: string; subtitle: string | null
  severity: Severity | null; status: string | null; assessment_id: string; updated_at: string | null
}
export interface GraphEdge {
  id: string; source: string; target: string; relation_type: RelationType; confidence: Confidence
  structural: boolean; editable: boolean; relationship_id: string | null; description: string
}
export interface GraphResponse {
  nodes: GraphNode[]; edges: GraphEdge[]
  stats: { nodes: number; edges: number; truncated: boolean; nodes_by_type: Record<string, number> }
}
export interface GraphNodeDetail { node: GraphNode; properties: Record<string, unknown>; neighbors: GraphNode[]; edges: GraphEdge[] }
export interface EdgeEndpoint { type: NodeType; id: string; label: string }
export interface StoredEdge {
  id: string; assessment_id: string; source: EdgeEndpoint; target: EdgeEndpoint
  relation_type: RelationType; confidence: Confidence; description: string; created_at: string; updated_at: string
}
export interface RelationTypeInfo { relation_type: RelationType; symmetric: boolean; allowed: { source: EdgeNodeType; target: EdgeNodeType }[] }

export interface Report {
  id: string; assessment_id: string; title: string; template: ReportTemplate; status: ReportStatus; author: string
  executive_summary: string; methodology: string; created_at: string; updated_at: string
  finding_ids: string[]; asset_ids: string[]; evidence_ids: string[]; remediation_ids: string[]
}
export interface ReportPreview {
  report: Report; html: string; markdown: string; generated_at: string
  stats: { findings: number; assets: number; evidence: number; remediations: number }
}

export interface DashboardTotals {
  assessments: number; active_assessments: number; assets: number; services: number
  findings: number; evidence: number; notes: number; reports: number
}
export interface RecentItem {
  type: string; id: string; title: string; subtitle: string | null; severity: Severity | null; status: string | null
  assessment_id: string; assessment_name: string; updated_at: string
}
export interface OutstandingTask {
  kind: string; message: string; assessment_id: string; assessment_name: string
  entity_type: string | null; entity_id: string | null; severity: Severity | null
}
export interface AssessmentProgress {
  id: string; name: string; status: AssessmentStatus; is_demo: boolean; progress_pct: number
  findings: number; open_tasks: number; updated_at: string
}
export interface DashboardStats {
  scope_assessment_id: string | null; totals: DashboardTotals
  findings_by_severity: Record<Severity, number>; findings_by_status: Record<FindingStatus, number>
  recent_assessments: Assessment[]; recent_findings: RecentItem[]; recent_activity: RecentItem[]
  assessment_progress: AssessmentProgress[]; outstanding_tasks: OutstandingTask[]; outstanding_total: number
}

export type OAuthProvider = 'google' | 'github' | 'apple'
export interface MetaInfo { version: string; demo_mode: boolean; registration_open: boolean; oauth_providers: OAuthProvider[] }

export interface NmapImportPort { port: number; protocol: string; name: string; version: string | null; action: 'new' | 'update' | 'unchanged' }
export interface NmapImportHost { name: string; address: string; action: 'new' | 'existing'; ports: NmapImportPort[] }
export interface NmapImportResult {
  committed: boolean
  counts: { hosts_new: number; hosts_existing: number; services_new: number; services_updated: number; services_unchanged: number; skipped_hosts: number; skipped_ports: number }
  hosts: NmapImportHost[]; hosts_listed: number; hosts_truncated: boolean
}

export interface ScannerImportIssue { title: string; severity: string; rule_id: string; action: 'new' | 'existing'; targets_total: number; links_new: number; sample_targets: string[] }
export interface ScannerImportResult {
  committed: boolean; tool: string; tool_label: string
  counts: { findings_new: number; findings_existing: number; assets_new: number; services_new: number; links_new: number; remediations_new: number; skipped_informational: number; skipped_targets: number }
  issues: ScannerImportIssue[]; issues_listed: number; issues_truncated: boolean
}
