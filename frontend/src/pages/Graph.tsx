import { useEffect, useMemo, useRef, useState } from 'react'
import cytoscape, { type Core, type ElementDefinition } from 'cytoscape'
import { Link, useSearchParams } from 'react-router-dom'
import { useResolvedTheme } from '../lib/theme'
import { ExternalLink, Link2, Maximize2, Network, Trash2 } from 'lucide-react'
import { api } from '../api/client'
import { useGet, useMutate } from '../api/hooks'
import type { Confidence, EdgeNodeType, GraphEdge, GraphNode, GraphNodeDetail, GraphResponse, NodeType, RelationType, RelationTypeInfo, Severity, StoredEdge } from '../api/types'
import { Modal } from '../components/Modal'
import { NeedsAssessment } from '../components/scope'
import { useToast } from '../components/toast'
import { Button, Card, ConfidenceBadge, ConfirmDialog, EmptyState, ErrorState, FormError, PageHeading, SearchInput, SelectField, Spinner, Tabs, TextArea, entityPath, useDebounced } from '../components/ui'
import { CONFIDENCES, CONFIDENCE_HELP, NODE_LABEL, NODE_TYPES, RELATION_LABEL, SEVERITIES, humanize } from '../lib/format'

const TYPE_COLOR: Record<NodeType, string> = {
  assessment: '#c9a7ff', asset: '#65a8ff', service: '#42d9c0', finding: '#fa7887', evidence: '#e6bd69', note: '#9aa7b8', remediation: '#72d4a2',
}
const SEV_COLOR: Record<Severity, string> = { critical: '#ff5d73', high: '#fa8a5a', medium: '#e6bd69', low: '#65a8ff', informational: '#8793a4' }
const trunc = (s: string, n = 26) => (s.length > n ? s.slice(0, n - 1) + '…' : s)

interface GraphColors { label: string; bg: string; edge: string; edgeLabel: string; selected: string }

/** Chrome colours come from the active theme (see theme.css) so the graph is readable in light and dark. */
function readColors(): GraphColors {
  const css = getComputedStyle(document.documentElement)
  const v = (name: string, fallback: string) => css.getPropertyValue(name).trim() || fallback
  return { label: v('--graph-label', '#c5cfdb'), bg: v('--graph-bg', '#0b0e13'), edge: v('--graph-edge', '#3a4658'), edgeLabel: v('--graph-edge-label', '#8793a4'), selected: v('--graph-selected', '#ffffff') }
}

function graphStyle(c: GraphColors): cytoscape.StylesheetJson {
  return [
        { selector: 'node', style: { 'background-color': 'data(color)', label: 'data(label)', color: c.label, 'font-size': 11, 'text-valign': 'bottom', 'text-margin-y': 4, width: 22, height: 22, 'border-width': 1, 'border-color': c.bg, 'text-outline-width': 2, 'text-outline-color': c.bg } },
        { selector: 'node[type = "assessment"]', style: { shape: 'round-rectangle', width: 34, height: 26 } },
        { selector: 'node[type = "finding"]', style: { shape: 'diamond', width: 26, height: 26 } },
        { selector: 'node[type = "evidence"]', style: { shape: 'round-rectangle' } },
        { selector: 'node[type = "note"]', style: { shape: 'rectangle', width: 16, height: 16 } },
        { selector: 'edge', style: { width: 1.2, 'line-color': c.edge, 'target-arrow-color': c.edge, 'target-arrow-shape': 'triangle', 'curve-style': 'bezier', 'arrow-scale': 0.8, opacity: 0.85 } },
        { selector: 'edge[structural = 0]', style: { label: 'data(label)', 'font-size': 8, color: c.edgeLabel, 'text-rotation': 'autorotate', 'text-background-color': c.bg, 'text-background-opacity': 0.8, 'text-background-padding': '2px', width: 1.8, 'line-color': '#65a8ff', 'target-arrow-color': '#65a8ff' } },
        { selector: 'edge[conf = "inferred"]', style: { 'line-style': 'dashed' } },
        { selector: 'edge[conf = "unverified"]', style: { 'line-style': 'dotted', 'line-color': '#e6bd69', 'target-arrow-color': '#e6bd69' } },
        { selector: ':selected', style: { 'border-width': 3, 'border-color': c.selected, 'line-color': c.selected, 'target-arrow-color': c.selected } },
        { selector: '.faded', style: { opacity: 0.12 } },
  ]
}

export default function Graph() {
  return <NeedsAssessment>{a => <GraphView assessmentId={a.id} readOnly={a.readOnly} />}</NeedsAssessment>
}

function GraphView({ assessmentId, readOnly }: { assessmentId: string; readOnly: boolean }) {
  const [types, setTypes] = useState<NodeType[]>([...NODE_TYPES])
  const [severity, setSeverity] = useState('')
  const [conf, setConf] = useState<Confidence[]>([...CONFIDENCES])
  const [q, setQ] = useState('')
  const [view, setView] = useState<'graph' | 'list'>('graph')
  const [params] = useSearchParams()
  const [selected, setSelected] = useState<string | null>(params.get('focus'))
  const dq = useDebounced(q)

  const graph = useGet<GraphResponse>('/graph', {
    assessment_id: assessmentId,
    node_type: types.length === NODE_TYPES.length ? undefined : types,
    severity: severity || undefined,
    q: dq || undefined,
    confidence: conf.length === CONFIDENCES.length ? undefined : conf,
  }, { keepPrevious: true })

  const firstRun = useRef(true)
  useEffect(() => { if (firstRun.current) { firstRun.current = false; return } setSelected(null) }, [assessmentId])
  const data = graph.data
  const sel = data?.nodes.find(n => n.id === selected) ?? null

  const toggle = <T extends string>(list: T[], set: (v: T[]) => void, v: T) => set(list.includes(v) ? list.filter(x => x !== v) : [...list, v])

  return (
    <section className="page-section graph-page">
      <PageHeading eyebrow="KNOWLEDGE GRAPH" title="Relationships" description="Every node is a real record. Solid lines are structural; dashed lines are relationships you recorded, with a confidence level." />
      <div className="graph-toolbar">
        <SearchInput label="Search the graph" placeholder="Search labels…" value={q} onChange={setQ} />
        <label className="filter-select"><span>Finding severity</span>
          <select value={severity} onChange={e => setSeverity(e.target.value)}>
            <option value="">All severities</option>{SEVERITIES.map(s => <option key={s} value={s}>{humanize(s)}</option>)}
          </select></label>
        <Tabs label="View" value={view} onChange={setView} tabs={[{ id: 'graph', label: 'Graph' }, { id: 'list', label: 'List' }]} />
      </div>
      <div className="chip-list" role="group" aria-label="Node types">
        {NODE_TYPES.map(t => (
          <button key={t} type="button" className={`chip ${types.includes(t) ? 'on' : ''}`} aria-pressed={types.includes(t)} onClick={() => toggle(types, setTypes, t)}>
            <span className="legend-dot" style={{ background: TYPE_COLOR[t] }} aria-hidden />{NODE_LABEL[t]}{data ? ` ${data.stats.nodes_by_type[t] ?? 0}` : ''}
          </button>))}
      </div>
      <div className="chip-list" role="group" aria-label="Confidence">
        {CONFIDENCES.map(c => (
          <button key={c} type="button" title={CONFIDENCE_HELP[c]} className={`chip ${conf.includes(c) ? 'on' : ''}`} aria-pressed={conf.includes(c)} onClick={() => toggle(conf, setConf, c)}>{humanize(c)}</button>))}
      </div>

      {graph.isLoading ? <Spinner /> : graph.error ? <ErrorState error={graph.error} onRetry={() => void graph.refetch()} /> : !data || data.nodes.length === 0 ? (
        <EmptyState icon={<Network size={22} />} title="Nothing to show">No records match the current filters, or this assessment has no data yet.</EmptyState>
      ) : (
        <div className="graph-layout">
          <div className="graph-main">
            {data.stats.truncated && <div className="banner-readonly" role="status">Showing the most recent {data.stats.nodes} nodes. Narrow the filters to see the rest.</div>}
            {view === 'graph'
              ? <Canvas data={data} selected={selected} onSelect={setSelected} />
              : <ListView data={data} selected={selected} onSelect={setSelected} />}
            <p className="muted-text graph-stats">{data.stats.nodes} nodes · {data.stats.edges} edges{graph.isFetching ? ' · updating…' : ''}</p>
          </div>
          <aside className="graph-side" aria-label="Selected node">
            {sel ? <NodePanel node={sel} readOnly={readOnly} nodes={data.nodes} onSelect={setSelected} /> : (
              <Card title="Select a node"><p className="muted-text">Choose a node in the graph or list to see its properties, neighbours and relationships.</p></Card>)}
          </aside>
        </div>
      )}
    </section>
  )
}

function Canvas({ data, selected, onSelect }: { data: GraphResponse; selected: string | null; onSelect: (id: string | null) => void }) {
  const box = useRef<HTMLDivElement>(null)
  const theme = useResolvedTheme()
  const cy = useRef<Core | null>(null)
  const onSelectRef = useRef(onSelect)
  onSelectRef.current = onSelect

  const elements = useMemo<ElementDefinition[]>(() => [
    ...data.nodes.map(n => ({ data: { id: n.id, label: trunc(n.label, 22), type: n.type, color: n.type === 'finding' && n.severity ? SEV_COLOR[n.severity as Severity] : TYPE_COLOR[n.type], full: n.label } })),
    ...data.edges.map(e => ({ data: { id: e.id, source: e.source, target: e.target, rel: e.relation_type, conf: e.confidence, structural: e.structural ? 1 : 0, label: e.structural ? '' : (RELATION_LABEL[e.relation_type] ?? e.relation_type) } })),
  ], [data])

  useEffect(() => {
    if (!box.current) return
    const instance = cytoscape({
      container: box.current,
      elements,
      wheelSensitivity: 0.25,
      minZoom: 0.1,
      maxZoom: 3,
      style: graphStyle(readColors()),
      layout: { name: 'cose', animate: false, nodeRepulsion: () => 200000, idealEdgeLength: () => 90, nodeOverlap: 30, gravity: 0.4, numIter: 2000, randomize: true, fit: true, padding: 40 },
    })
    instance.on('tap', 'node', e => onSelectRef.current(e.target.id()))
    instance.on('tap', e => { if (e.target === instance) onSelectRef.current(null) })
    cy.current = instance
    return () => { instance.destroy(); cy.current = null }
  }, [elements])

  useEffect(() => { cy.current?.style(graphStyle(readColors())) }, [theme]) // restyle in place: no re-layout

  useEffect(() => {
    const c = cy.current
    if (!c) return
    c.elements().removeClass('faded').unselect()
    if (selected) {
      const n = c.getElementById(selected)
      if (n.nonempty()) { n.select(); c.elements().not(n.closedNeighborhood()).addClass('faded') }
    }
  }, [selected, elements])

  return (
    <div className="graph-canvas-wrap">
      <div ref={box} className="graph-canvas" role="img" aria-label={`Knowledge graph with ${data.stats.nodes} nodes and ${data.stats.edges} edges. The List view offers the same data as text.`} />
      <button type="button" className="icon-btn graph-fit" aria-label="Fit graph to view" title="Fit to view" onClick={() => cy.current?.fit(undefined, 30)}><Maximize2 size={16} /></button>
    </div>
  )
}

function ListView({ data, selected, onSelect }: { data: GraphResponse; selected: string | null; onSelect: (id: string) => void }) {
  const degree = useMemo(() => {
    const d: Record<string, number> = {}
    data.edges.forEach(e => { d[e.source] = (d[e.source] ?? 0) + 1; d[e.target] = (d[e.target] ?? 0) + 1 })
    return d
  }, [data])
  return (
    <div className="table-wrap">
      <table className="data-table">
        <thead><tr><th>Type</th><th>Label</th><th>Detail</th><th>Links</th></tr></thead>
        <tbody>{data.nodes.map(n => (
          <tr key={n.id} className={`clickable ${selected === n.id ? 'selected' : ''}`}>
            <td><span className="legend-dot" style={{ background: TYPE_COLOR[n.type] }} aria-hidden /> {NODE_LABEL[n.type]}</td>
            <td><button type="button" className="link-button" onClick={() => onSelect(n.id)}>{n.label}</button></td>
            <td className="muted-text">{n.subtitle ?? ''}</td>
            <td>{degree[n.id] ?? 0}</td>
          </tr>))}</tbody>
      </table>
    </div>
  )
}

function NodePanel({ node, nodes, readOnly, onSelect }: { node: GraphNode; nodes: GraphNode[]; readOnly: boolean; onSelect: (id: string) => void }) {
  const detail = useGet<GraphNodeDetail>(`/graph/nodes/${node.type}/${node.ref_id}`)
  const [linking, setLinking] = useState(false)
  const [removing, setRemoving] = useState<GraphEdge | null>(null)
  const toast = useToast()
  const del = useMutate((id: string) => api.del(`/relationships/${id}`))
  const props = detail.data?.properties ?? {}
  const extra = { assetId: typeof props.asset_id === 'string' ? props.asset_id : undefined, findingId: typeof props.finding_id === 'string' ? props.finding_id : undefined }
  const path = node.type === 'assessment' ? '/assessments/' + node.ref_id : entityPath(node.type, node.ref_id, extra)
  const byId = new Map([...nodes, ...(detail.data?.neighbors ?? [])].map(n => [n.id, n]))
  const canLink = !readOnly && node.type !== 'assessment'

  return (
    <Card title={node.label} subtitle={NODE_LABEL[node.type]}
      actions={path ? <Link className="btn ghost" to={path}><ExternalLink size={14} /> Open</Link> : undefined}>
      <div className="card-body">
        {detail.isLoading ? <Spinner /> : detail.error ? <ErrorState error={detail.error} onRetry={() => void detail.refetch()} /> : (
          <>
            <dl className="kv-list">
              {Object.entries(props).filter(([, v]) => v !== null && v !== '').map(([k, v]) => (
                <div key={k}><dt>{humanize(k)}</dt><dd className={k === 'sha256' ? 'mono' : 'prewrap'}>{String(v)}</dd></div>))}
            </dl>
            <h3 className="sub-h">Connections</h3>
            {detail.data!.edges.length === 0 ? <p className="muted-text">No connections yet.</p> : (
              <ul className="plain-list">{detail.data!.edges.map(e => {
                const otherId = e.source === node.id ? e.target : e.source
                const other = byId.get(otherId)
                return (
                  <li key={e.id} className="conn-row">
                    <span className="muted-text">{e.source === node.id ? '→' : '←'} {RELATION_LABEL[e.relation_type] ?? humanize(e.relation_type)}</span>
                    <button type="button" className="link-button" onClick={() => onSelect(otherId)}>{other?.label ?? otherId}</button>
                    {!e.structural && <ConfidenceBadge value={e.confidence as Confidence} />}
                    {e.editable && !readOnly && <button type="button" className="icon-btn" aria-label={`Remove relationship to ${other?.label ?? 'node'}`} onClick={() => setRemoving(e)}><Trash2 size={14} /></button>}
                  </li>)
              })}</ul>)}
            {canLink && <Button onClick={() => setLinking(true)}><Link2 size={14} /> Add relationship</Button>}
          </>)}
      </div>
      {linking && <RelationshipModal node={node} nodes={nodes} onClose={() => setLinking(false)} />}
      {removing && (
        <ConfirmDialog title="Remove relationship" confirmLabel="Remove" pending={del.isPending} error={del.error}
          onCancel={() => setRemoving(null)}
          onConfirm={() => del.mutate(removing.relationship_id as string, { onSuccess: () => { toast('Relationship removed.'); setRemoving(null) } })}>
          This removes only the link. Both records are kept.
        </ConfirmDialog>)}
    </Card>
  )
}

function RelationshipModal({ node, nodes, onClose }: { node: GraphNode; nodes: GraphNode[]; onClose: () => void }) {
  const toast = useToast()
  const types = useGet<RelationTypeInfo[]>('/relationships/types')
  const [rel, setRel] = useState('')
  const [target, setTarget] = useState('')
  const [confidence, setConfidence] = useState<Confidence>('confirmed')
  const [description, setDescription] = useState('')
  const m = useMutate((body: Record<string, unknown>) => api.post<StoredEdge>('/relationships', body))

  // Options: every (relation, direction) in which this node can be an endpoint.
  const options = useMemo(() => {
    const out: { key: string; label: string; relation: RelationType; nodeIsSource: boolean; otherType: EdgeNodeType }[] = []
    for (const t of types.data ?? []) {
      for (const p of t.allowed) {
        if (p.source === node.type) out.push({ key: `${t.relation_type}|s|${p.target}`, label: `${RELATION_LABEL[t.relation_type]} → ${NODE_LABEL[p.target]}`, relation: t.relation_type, nodeIsSource: true, otherType: p.target })
        if (p.target === node.type && p.source !== p.target) out.push({ key: `${t.relation_type}|t|${p.source}`, label: `${NODE_LABEL[p.source]} ${RELATION_LABEL[t.relation_type]} this`, relation: t.relation_type, nodeIsSource: false, otherType: p.source })
      }
    }
    return out
  }, [types.data, node.type])
  const chosen = options.find(o => o.key === rel)
  const candidates = chosen ? nodes.filter(n => n.type === chosen.otherType && n.id !== node.id) : []

  const submit = () => {
    if (!chosen) return
    const other = nodes.find(n => n.id === target)
    if (!other) return
    const a = chosen.nodeIsSource ? node : other, b = chosen.nodeIsSource ? other : node
    m.mutate({ source_type: a.type, source_id: a.ref_id, target_type: b.type, target_id: b.ref_id, relation_type: chosen.relation, confidence, description }, {
      onSuccess: () => { toast('Relationship added.'); onClose() },
    })
  }
  return (
    <Modal title="Add relationship" eyebrow={node.label} onClose={onClose} busy={m.isPending}
      footer={<><Button onClick={onClose} disabled={m.isPending}>Cancel</Button><Button variant="primary" loading={m.isPending} disabled={!chosen || !target} onClick={submit}>Add</Button></>}>
      {types.isLoading ? <Spinner /> : types.error ? <ErrorState error={types.error} /> : (
        <div className="form-grid">
          <SelectField label="Relationship" value={rel} onChange={e => { setRel(e.target.value); setTarget('') }} placeholder="Select…" options={options.map(o => ({ value: o.key, label: o.label }))} data-autofocus />
          <SelectField label="Other record" value={target} onChange={e => setTarget(e.target.value)} disabled={!chosen} placeholder={chosen ? (candidates.length ? 'Select…' : 'None in the current graph view') : 'Choose a relationship first'} options={candidates.map(n => ({ value: n.id, label: n.label }))}
            hint="Only records shown in the graph with the current filters are listed." />
          <SelectField label="Confidence" value={confidence} onChange={e => setConfidence(e.target.value as Confidence)} options={CONFIDENCES.map(c => ({ value: c, label: humanize(c) }))} hint={CONFIDENCE_HELP[confidence]} />
          <TextArea label="Note (optional)" rows={2} maxLength={5000} value={description} onChange={e => setDescription(e.target.value)} />
          <FormError error={m.error} />
        </div>)}
    </Modal>
  )
}
