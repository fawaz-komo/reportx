import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Link2, Unlink } from 'lucide-react'
import { api } from '../api/client'
import { useGet, useMutate } from '../api/hooks'
import type { EdgeNodeType, LinkedNode, Page, PickRecord, RelationType } from '../api/types'
import { useToast } from './toast'
import { Modal } from './Modal'
import { Button, ConfidenceBadge, FormError, IconButton, SelectField, Spinner, entityPath } from './ui'
import { humanize } from '../lib/format'

/** List of records linked through stored relationships, with optional unlink buttons. */
export function LinkedList({ items, empty, canEdit, showConfidence = true }: { items: LinkedNode[]; empty: string; canEdit: boolean; showConfidence?: boolean }) {
  const toast = useToast()
  const unlink = useMutate((id: string) => api.del(`/relationships/${id}`))
  if (!items.length) return <p className="muted-text">{empty}</p>
  return (
    <ul className="linked-list">
      {items.map(n => {
        const to = entityPath(n.type, n.id)
        return (
          <li key={`${n.relationship_id}${n.id}`}>
            <span className="chip-type">{humanize(n.type)}</span>
            {to ? <Link to={to} className="entity-link">{n.label}</Link> : n.label}
            {showConfidence && n.confidence && n.confidence !== 'confirmed' && <ConfidenceBadge value={n.confidence} />}
            {canEdit && n.relationship_id && (
              <IconButton label={`Remove link to ${n.label}`} disabled={unlink.isPending} onClick={() => unlink.mutate(n.relationship_id as string, { onSuccess: () => toast('Link removed.'), onError: e => toast(e.message, 'error') })}><Unlink size={14} /></IconButton>
            )}
          </li>
        )
      })}
    </ul>
  )
}

interface PickerProps {
  assessmentId: string
  title: string
  /** record type to pick from */
  pick: { type: EdgeNodeType; path: string; label: (x: PickRecord) => string | undefined }
  exclude: string[]
  /** build the relationship from the chosen record */
  build: (chosenId: string) => { source_type: EdgeNodeType; source_id: string; target_type: EdgeNodeType; target_id: string; relation_type: RelationType }
  onClose: () => void
}

/** Link an existing record: choose it from a list and create the stored relationship. */
export function LinkPicker({ assessmentId, title, pick, exclude, build, onClose }: PickerProps) {
  const toast = useToast()
  const list = useGet<Page<PickRecord>>(pick.path, { assessment_id: assessmentId, page_size: 200 })
  const [chosen, setChosen] = useState('')
  const m = useMutate((id: string) => api.post('/relationships', build(id)))
  const options = (list.data?.items ?? []).filter(x => !exclude.includes(x.id)).map(x => ({ value: x.id as string, label: pick.label(x) ?? '' }))
  return (
    <Modal title={title} eyebrow="LINK" onClose={onClose} size="sm" busy={m.isPending}
      footer={<><Button onClick={onClose} disabled={m.isPending}>Cancel</Button><Button variant="primary" loading={m.isPending} disabled={!chosen} onClick={() => m.mutate(chosen, { onSuccess: () => { toast('Linked.'); onClose() } })}><Link2 size={14} /> Link</Button></>}>
      {list.isLoading ? <Spinner /> : <SelectField label="Choose a record" value={chosen} onChange={e => setChosen(e.target.value)} options={options} placeholder={options.length ? 'Select…' : 'Nothing available to link'} data-autofocus />}
      <FormError error={list.error ?? m.error} />
    </Modal>
  )
}
