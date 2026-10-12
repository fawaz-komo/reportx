import { forwardRef, useId, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from 'react'
import { AlertTriangle, ChevronLeft, ChevronRight, Loader2, Search } from 'lucide-react'
import { Link } from 'react-router-dom'
import { ApiError } from '../api/client'
import type { Confidence, Page } from '../api/types'
import { humanize } from '../lib/format'
import { Modal } from './Modal'

// ---------------------------------------------------------------- buttons
interface BtnProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger'
  loading?: boolean
  block?: boolean
}
export function Button({ variant = 'secondary', loading, block, className = '', children, disabled, type = 'button', ...rest }: BtnProps) {
  return (
    <button {...rest} type={type} disabled={disabled || loading} aria-busy={loading || undefined}
      className={`btn ${variant} ${block ? 'block' : ''} ${className}`}>
      {loading && <Loader2 size={14} className="spin" aria-hidden />}
      {children}
    </button>
  )
}

export function IconButton({ label, children, className = '', ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { label: string }) {
  return <button type="button" {...rest} aria-label={label} title={label} className={`icon-btn ${className}`}>{children}</button>
}

// ---------------------------------------------------------------- badges
export function SeverityBadge({ value }: { value: string }) {
  return <span className={`severity ${value}`}><span className="severity-dot" aria-hidden />{humanize(value)}</span>
}
export function StatusBadge({ value }: { value: string }) {
  return <span className={`status status-${value.replace(/_/g, '-')}`}>{humanize(value)}</span>
}
export function ConfidenceBadge({ value }: { value: Confidence }) {
  return <span className={`conf conf-${value}`}><span className="conf-line" aria-hidden />{humanize(value)}</span>
}
export function DemoBadge() { return <span className="demo-badge" title="Demo data created by the seed script">DEMO</span> }

// ---------------------------------------------------------------- states
export function Spinner({ label = 'Loading' }: { label?: string }) {
  return <div className="state-block" role="status"><Loader2 className="spin" size={22} aria-hidden /><span>{label}…</span></div>
}

export function EmptyState({ icon, title, children, action }: { icon?: ReactNode; title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="empty-state">
      {icon && <div className="empty-icon" aria-hidden>{icon}</div>}
      <strong>{title}</strong>
      {children && <p>{children}</p>}
      {action}
    </div>
  )
}

export function errorMessage(e: unknown): string {
  if (e instanceof ApiError) return e.message
  return e instanceof Error ? e.message : 'Something went wrong.'
}

export function ErrorState({ error, onRetry, title = 'Could not load this data' }: { error: unknown; onRetry?: () => void; title?: string }) {
  const api = error instanceof ApiError ? error : null
  return (
    <div className="error-state" role="alert">
      <AlertTriangle size={22} aria-hidden />
      <strong>{api?.isNetwork ? 'The server is unreachable' : title}</strong>
      <p>{errorMessage(error)}</p>
      {api?.requestId && <small>Reference: {api.requestId}</small>}
      {onRetry && <Button onClick={onRetry}>Try again</Button>}
    </div>
  )
}

/** Inline banner for a failed submit (validation summary or server error). */
export function FormError({ error }: { error: unknown }) {
  if (!error) return null
  const api = error instanceof ApiError ? error : null
  const unmatched = api?.details.length ? api.details.filter(d => !d.field) : []
  return (
    <div className="form-error" role="alert">
      <AlertTriangle size={15} aria-hidden />
      <div>
        <strong>{errorMessage(error)}</strong>
        {unmatched.map((d, i) => <div key={i}>{d.message}</div>)}
      </div>
    </div>
  )
}

// ---------------------------------------------------------------- form fields
interface FieldProps { label: string; error?: string; hint?: string; required?: boolean; children: (id: string, describedBy: string | undefined) => ReactNode }
export function Field({ label, error, hint, required, children }: FieldProps) {
  const id = useId()
  const descId = error || hint ? `${id}-desc` : undefined
  return (
    <div className={`field ${error ? 'has-error' : ''}`}>
      <label className="field-label" htmlFor={id}>{label}{required && <span aria-hidden> *</span>}{required && <span className="sr-only"> (required)</span>}</label>
      {children(id, descId)}
      {(error || hint) && <div id={descId} className={error ? 'field-error' : 'field-hint'}>{error ?? hint}</div>}
    </div>
  )
}

type InputProps = InputHTMLAttributes<HTMLInputElement> & { label: string; error?: string; hint?: string }
export const TextField = forwardRef<HTMLInputElement, InputProps>(function TextField({ label, error, hint, required, ...rest }, ref) {
  return <Field label={label} error={error} hint={hint} required={required}>{(id, d) => <input ref={ref} id={id} className="field-control" aria-invalid={!!error} aria-describedby={d} required={required} {...rest} />}</Field>
})

type AreaProps = TextareaHTMLAttributes<HTMLTextAreaElement> & { label: string; error?: string; hint?: string }
export function TextArea({ label, error, hint, required, rows = 4, ...rest }: AreaProps) {
  return <Field label={label} error={error} hint={hint} required={required}>{(id, d) => <textarea id={id} rows={rows} className="field-control area" aria-invalid={!!error} aria-describedby={d} required={required} {...rest} />}</Field>
}

type SelectProps = SelectHTMLAttributes<HTMLSelectElement> & { label: string; error?: string; hint?: string; options: { value: string; label: string }[]; placeholder?: string }
export function SelectField({ label, error, hint, options, placeholder, required, ...rest }: SelectProps) {
  return (
    <Field label={label} error={error} hint={hint} required={required}>
      {(id, d) => (
        <select id={id} className="field-control" aria-invalid={!!error} aria-describedby={d} required={required} {...rest}>
          {placeholder !== undefined && <option value="">{placeholder}</option>}
          {options.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
      )}
    </Field>
  )
}

export function SearchInput({ value, onChange, placeholder, label }: { value: string; onChange: (v: string) => void; placeholder: string; label: string }) {
  return (
    <div className="table-search">
      <Search size={15} aria-hidden />
      <input aria-label={label} placeholder={placeholder} value={value} onChange={e => onChange(e.target.value)} />
    </div>
  )
}

export function FilterSelect({ label, value, onChange, options, all }: { label: string; value: string; onChange: (v: string) => void; options: { value: string; label: string }[]; all: string }) {
  return (
    <select className="filter-select" aria-label={label} value={value} onChange={e => onChange(e.target.value)}>
      <option value="">{all}</option>
      {options.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
    </select>
  )
}

/** Checkbox list with select all / none, used for report selections and multi-link pickers. */
export function CheckList<T extends { id: string }>({ items, selected, onChange, render, empty, label }: {
  items: T[]; selected: string[]; onChange: (ids: string[]) => void; render: (item: T) => ReactNode; empty: string; label: string
}) {
  const set = new Set(selected)
  const toggle = (id: string) => onChange(set.has(id) ? selected.filter(x => x !== id) : [...selected, id])
  if (!items.length) return <p className="muted-text">{empty}</p>
  return (
    <div className="checklist" role="group" aria-label={label}>
      <div className="checklist-actions">
        <button type="button" className="text-link" onClick={() => onChange(items.map(i => i.id))}>Select all</button>
        <button type="button" className="text-link" onClick={() => onChange([])}>Select none</button>
        <span className="muted-text">{selected.length} of {items.length} selected</span>
      </div>
      <ul>
        {items.map(i => (
          <li key={i.id}><label><input type="checkbox" checked={set.has(i.id)} onChange={() => toggle(i.id)} /><span>{render(i)}</span></label></li>
        ))}
      </ul>
    </div>
  )
}

// ---------------------------------------------------------------- layout helpers
export function PageHeading({ eyebrow, title, description, actions }: { eyebrow?: string; title: string; description?: string; actions?: ReactNode }) {
  return (
    <div className="page-heading">
      <div>
        {eyebrow && <div className="eyebrow">{eyebrow}</div>}
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {actions && <div className="heading-actions">{actions}</div>}
    </div>
  )
}

export function Card({ title, subtitle, actions, children, className = '' }: { title?: string; subtitle?: string; actions?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`content-card ${className}`}>
      {(title || actions) && (
        <div className="card-heading">
          <div>{title && <h3>{title}</h3>}{subtitle && <p>{subtitle}</p>}</div>
          {actions}
        </div>
      )}
      <div className="card-body">{children}</div>
    </section>
  )
}

export function Tabs<T extends string>({ tabs, value, onChange, label }: { tabs: { id: T; label: string; count?: number }[]; value: T; onChange: (t: T) => void; label: string }) {
  return (
    <div className="tabs" role="tablist" aria-label={label}>
      {tabs.map(t => (
        <button key={t.id} role="tab" type="button" aria-selected={value === t.id} className={`tab ${value === t.id ? 'active' : ''}`} onClick={() => onChange(t.id)}>
          {t.label}{t.count !== undefined && <span className="tab-count">{t.count}</span>}
        </button>
      ))}
    </div>
  )
}

export function Pagination<T>({ page, onPage, shown }: { page: Page<T> | undefined; onPage: (p: number) => void; shown?: string }) {
  if (!page) return null
  const first = page.total === 0 ? 0 : (page.page - 1) * page.page_size + 1
  const last = Math.min(page.total, page.page * page.page_size)
  return (
    <nav className="pagination" aria-label="Pagination">
      <span>{page.total === 0 ? `No ${shown ?? 'items'}` : <>Showing <strong>{first}–{last}</strong> of {page.total} {shown ?? 'items'}</>}</span>
      <div>
        <Button variant="ghost" disabled={page.page <= 1} onClick={() => onPage(page.page - 1)} aria-label="Previous page"><ChevronLeft size={15} /></Button>
        <span className="page-indicator">Page {page.page} of {page.pages}</span>
        <Button variant="ghost" disabled={page.page >= page.pages} onClick={() => onPage(page.page + 1)} aria-label="Next page"><ChevronRight size={15} /></Button>
      </div>
    </nav>
  )
}

export function ConfirmDialog({ title, children, confirmLabel = 'Delete', onConfirm, onCancel, pending, error, requireText }: {
  title: string; children: ReactNode; confirmLabel?: string; onConfirm: () => void; onCancel: () => void; pending?: boolean; error?: unknown
  /** When set, the person must type this text to enable the confirm button (for destructive bulk deletes). */
  requireText?: string
}) {
  const typed = useTypedConfirm(requireText)
  return (
    <Modal title={title} onClose={onCancel} size="sm" busy={pending}
      footer={<><Button onClick={onCancel} disabled={pending}>Cancel</Button><Button variant="danger" loading={pending} disabled={!typed.ok} onClick={onConfirm}>{confirmLabel}</Button></>}>
      <div className="confirm-body">{children}</div>
      {requireText && typed.field}
      <FormError error={error} />
    </Modal>
  )
}

import { useState } from 'react'
function useTypedConfirm(required?: string) {
  const [text, setText] = useState('')
  return {
    ok: !required || text.trim() === required,
    field: required ? <TextField label={`Type "${required}" to confirm`} value={text} onChange={e => setText(e.target.value)} autoComplete="off" data-autofocus /> : null,
  }
}

export function EntityLink({ type, id, children, assetId, findingId }: { type: string; id: string; children: ReactNode; assetId?: string; findingId?: string }) {
  const to = entityPath(type, id, { assetId, findingId })
  return to ? <Link className="entity-link" to={to}>{children}</Link> : <>{children}</>
}

export function entityPath(type: string, id: string, extra: { assetId?: string; findingId?: string } = {}): string | null {
  switch (type) {
    case 'assessment': return `/assessments/${id}`
    case 'asset': return `/assets/${id}`
    case 'service': return extra.assetId ? `/assets/${extra.assetId}` : null
    case 'finding': return `/findings/${id}`
    case 'evidence': return `/evidence/${id}`
    case 'note': return `/notes?open=${id}`
    case 'remediation': return extra.findingId ? `/findings/${extra.findingId}` : null
    case 'report': return `/reports/${id}`
    default: return null
  }
}

export function useDebounced<T>(value: T, ms = 300): T {
  const [v, setV] = useState(value)
  useEffectDebounce(value, ms, setV)
  return v
}
import { useEffect } from 'react'
function useEffectDebounce<T>(value: T, ms: number, set: (v: T) => void) {
  useEffect(() => { const t = setTimeout(() => set(value), ms); return () => clearTimeout(t) }, [value, ms, set])
}
