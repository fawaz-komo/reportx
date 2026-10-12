import { describe, expect, it } from 'vitest'
import { ApiError, buildQuery, parseError } from '../api/client'
import { formatBytes, greeting, humanize, isoToLocal, localToIso, timeAgo } from './format'

describe('format helpers', () => {
  it('humanizes enum values', () => {
    expect(humanize('needs_review')).toBe('Needs review')
    expect(humanize(null)).toBe('')
  })
  it('formats bytes', () => {
    expect(formatBytes(512)).toBe('512 B')
    expect(formatBytes(2048)).toBe('2.0 KB')
    expect(formatBytes(5 * 1024 ** 2)).toBe('5.0 MB')
  })
  it('describes relative time', () => {
    const now = Date.parse('2026-10-12T12:00:00Z')
    expect(timeAgo('2026-10-12T11:59:40Z', now)).toBe('just now')
    expect(timeAgo('2026-10-12T11:15:00Z', now)).toBe('45 min ago')
    expect(timeAgo('2026-10-11T12:00:00Z', now)).toBe('1 d ago')
    expect(timeAgo('2026-10-12T09:00:00Z', now)).toBe('3 h ago')
  })
  it('greets by time of day', () => {
    expect(greeting(new Date(2026, 9, 12, 8))).toBe('Good morning')
    expect(greeting(new Date(2026, 9, 12, 14))).toBe('Good afternoon')
    expect(greeting(new Date(2026, 9, 12, 21))).toBe('Good evening')
  })
  it('round-trips datetime-local values', () => {
    const iso = localToIso('2026-10-12T09:30')!
    expect(isoToLocal(iso)).toBe('2026-10-12T09:30')
    expect(localToIso('')).toBeNull()
  })
})

describe('api client helpers', () => {
  it('builds query strings, repeating arrays and skipping empty values', () => {
    expect(buildQuery({ a: 1, b: ['x', 'y'], c: '', d: undefined, e: null, f: false })).toBe('?a=1&b=x&b=y&f=false')
    expect(buildQuery({})).toBe('')
  })
  it('parses the standard error shape', async () => {
    const body = { error: { code: 'validation_error', message: 'bad', details: [{ field: 'title', message: 'too short', code: 'x' }], request_id: 'r1' } }
    const err = await parseError(new Response(JSON.stringify(body), { status: 422 }))
    expect(err).toBeInstanceOf(ApiError)
    expect(err.status).toBe(422)
    expect(err.fieldErrors()).toEqual({ title: 'too short' })
    expect(err.requestId).toBe('r1')
  })
  it('falls back gracefully for non-JSON errors', async () => {
    const err = await parseError(new Response('<html>boom</html>', { status: 502 }))
    expect(err.status).toBe(502)
    expect(err.message).toContain('502')
  })
})
