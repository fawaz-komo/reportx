import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Boxes, Bug, FileText, FolderOpen, Search, StickyNote, type LucideIcon } from 'lucide-react'
import { useActiveAssessment } from '../auth/ActiveAssessment'
import { useGet } from '../api/hooks'
import type { Asset, Evidence, Finding, Note, Page } from '../api/types'
import { Modal } from './Modal'
import { useDebounced } from './ui'

interface Item { key: string; group: string; label: string; meta?: string; icon: LucideIcon; to: string }

const PAGES: Item[] = [
  ['Overview', '/'], ['Assessments', '/assessments'], ['Knowledge graph', '/graph'], ['Findings', '/findings'], ['Evidence', '/evidence'],
  ['Assets & services', '/assets'], ['Notes', '/notes'], ['Reports', '/reports'], ['Settings', '/settings'],
].map(([label, to]) => ({ key: `p:${to}`, group: 'Pages', label, icon: FileText, to }))

/** Ctrl/Cmd+K search. Pages are local; records are searched on the server within the active assessment. */
export function CommandPalette({ onClose }: { onClose: () => void }) {
  const [q, setQ] = useState('')
  const [index, setIndex] = useState(0)
  const dq = useDebounced(q.trim(), 250)
  const { activeId } = useActiveAssessment()
  const navigate = useNavigate()
  const on = dq.length >= 2 && !!activeId
  const params = { assessment_id: activeId ?? undefined, q: dq, page_size: 5 }
  const findings = useGet<Page<Finding>>(on ? '/findings' : null, params)
  const assets = useGet<Page<Asset>>(on ? '/assets' : null, params)
  const evidence = useGet<Page<Evidence>>(on ? '/evidence' : null, params)
  const notes = useGet<Page<Note>>(on ? '/notes' : null, params)

  const items = useMemo<Item[]>(() => {
    const pages = PAGES.filter(p => p.label.toLowerCase().includes(q.trim().toLowerCase()))
    return [
      ...pages,
      ...(findings.data?.items ?? []).map(f => ({ key: `f:${f.id}`, group: 'Findings', label: f.title, meta: f.display_id, icon: Bug, to: `/findings/${f.id}` })),
      ...(assets.data?.items ?? []).map(a => ({ key: `a:${a.id}`, group: 'Assets', label: a.name, meta: a.asset_type.replace(/_/g, ' '), icon: Boxes, to: `/assets/${a.id}` })),
      ...(evidence.data?.items ?? []).map(e => ({ key: `e:${e.id}`, group: 'Evidence', label: e.filename, icon: FolderOpen, to: `/evidence/${e.id}` })),
      ...(notes.data?.items ?? []).map(n => ({ key: `n:${n.id}`, group: 'Notes', label: n.title, icon: StickyNote, to: `/notes?open=${n.id}` })),
    ]
  }, [q, findings.data, assets.data, evidence.data, notes.data])

  useEffect(() => setIndex(0), [q])
  const go = (item: Item | undefined) => { if (item) { navigate(item.to); onClose() } }
  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); setIndex(i => Math.min(i + 1, items.length - 1)) }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setIndex(i => Math.max(i - 1, 0)) }
    else if (e.key === 'Enter') { e.preventDefault(); go(items[index]) }
  }
  const searching = on && (findings.isFetching || assets.isFetching || evidence.isFetching || notes.isFetching)
  let lastGroup = ''
  return (
    <Modal title="Search" onClose={onClose} size="md">
      <div onKeyDown={onKeyDown}>
        <div className="command-search"><Search size={18} aria-hidden />
          <input data-autofocus role="combobox" aria-expanded aria-controls="cmd-list" aria-activedescendant={items[index] ? `cmd-${items[index].key}` : undefined}
            aria-label="Search pages and records" placeholder={activeId ? 'Search pages, findings, assets, evidence, notes…' : 'Search pages…'} value={q} onChange={e => setQ(e.target.value)} />
        </div>
        <ul id="cmd-list" className="command-list" role="listbox" aria-label="Results">
          {items.map((it, i) => {
            const header = it.group !== lastGroup ? it.group : null
            lastGroup = it.group
            return (
              <li key={it.key} role="presentation">
                {header && <div className="command-label">{header.toUpperCase()}</div>}
                <button id={`cmd-${it.key}`} role="option" aria-selected={i === index} className={`command-item ${i === index ? 'active' : ''}`} onMouseEnter={() => setIndex(i)} onClick={() => go(it)}>
                  <it.icon size={16} aria-hidden /><span>{it.label}</span>{it.meta && <span className="command-meta">{it.meta}</span>}
                </button>
              </li>
            )
          })}
          {!items.length && !searching && <li className="command-empty">No results for “{q}”.</li>}
          {searching && <li className="command-empty">Searching…</li>}
        </ul>
        {!activeId && <p className="command-hint">Create an assessment to search its records.</p>}
      </div>
    </Modal>
  )
}
