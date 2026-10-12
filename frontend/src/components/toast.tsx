import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from 'react'
import { AlertTriangle, CheckCircle2, X } from 'lucide-react'

type Kind = 'success' | 'error'
interface ToastItem { id: number; message: string; kind: Kind }
const Ctx = createContext<{ notify: (message: string, kind?: Kind) => void } | null>(null)

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([])
  const nextId = useRef(1)
  const dismiss = useCallback((id: number) => setItems(list => list.filter(t => t.id !== id)), [])
  const notify = useCallback((message: string, kind: Kind = 'success') => {
    const id = nextId.current++
    setItems(list => [...list.slice(-3), { id, message, kind }])
    window.setTimeout(() => dismiss(id), kind === 'error' ? 8000 : 4000)
  }, [dismiss])
  const value = useMemo(() => ({ notify }), [notify])
  return (
    <Ctx.Provider value={value}>
      {children}
      <div className="toast-region" role="region" aria-label="Notifications" aria-live="polite">
        {items.map(t => (
          <div key={t.id} className={`toast ${t.kind}`} role={t.kind === 'error' ? 'alert' : 'status'}>
            {t.kind === 'error' ? <AlertTriangle size={17} /> : <CheckCircle2 size={17} />}
            <span>{t.message}</span>
            <button className="icon-btn" aria-label="Dismiss notification" onClick={() => dismiss(t.id)}><X size={15} /></button>
          </div>
        ))}
      </div>
    </Ctx.Provider>
  )
}

export function useToast() {
  const v = useContext(Ctx)
  if (!v) throw new Error('useToast must be used inside ToastProvider')
  return v.notify
}
