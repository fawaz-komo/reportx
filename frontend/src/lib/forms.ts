import { ApiError } from '../api/client'

/** Look up a server-side validation message for a field (also matches nested paths like "references.0"). */
export function fieldErrorLookup(error: unknown): (name: string) => string | undefined {
  if (!(error instanceof ApiError) || !error.details.length) return () => undefined
  const map = error.fieldErrors()
  return name => map[name] ?? Object.entries(map).find(([k]) => k.startsWith(`${name}.`))?.[1]
}

export const emptyToNull = (v: string): string | null => (v.trim() === '' ? null : v.trim())

/** Strip empty strings from a PATCH body for optional text fields, sending null so the server clears them. */
export function splitLines(v: string): string[] {
  return v.split('\n').map(x => x.trim()).filter(Boolean)
}
