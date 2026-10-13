import { useState, type ReactNode } from 'react'
import { Briefcase } from 'lucide-react'
import { useActiveAssessment } from '../auth/ActiveAssessment'
import { AssessmentFormModal } from './forms'
import { Button, EmptyState } from './ui'

/** Renders children only when an assessment is active; otherwise guides the person to create one. */
export function NeedsAssessment({ children }: { children: (a: { id: string; name: string; readOnly: boolean }) => ReactNode }) {
  const { active, readOnly, select } = useActiveAssessment()
  const [creating, setCreating] = useState(false)
  if (!active) {
    return (
      <>
        <EmptyState icon={<Briefcase size={22} />} title="Create your first assessment"
          action={<Button variant="primary" onClick={() => setCreating(true)}>New assessment</Button>}>
          Every asset, finding, piece of evidence and report belongs to an assessment, which keeps each engagement's data separate.
        </EmptyState>
        {creating && <AssessmentFormModal onClose={() => setCreating(false)} onSaved={a => select(a.id)} />}
      </>
    )
  }
  return <>{children({ id: active.id, name: active.name, readOnly })}</>
}
