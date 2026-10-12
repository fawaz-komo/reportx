// Thin fetch wrapper. All server communication goes through here.
//  - Base URL comes from VITE_API_URL (default "/api/v1").
//  - The access token lives in sessionStorage (cleared when the tab closes).
//  - Failures are surfaced as ApiError. There is deliberately NO mock-data fallback.

export const API_URL: string = ((import.meta.env.VITE_API_URL as string | undefined) ?? '/api/v1').replace(/\/+$/, '')

const TOKEN_KEY = 'reportx.token'

export interface FieldIssue { field: string; message: string; code: string }

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly details: FieldIssue[]
  readonly requestId: string | null
  constructor(status: number, code: string, message: string, details: FieldIssue[] = [], requestId: string | null = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
    this.requestId = requestId
  }
  get isNetwork() { return this.status === 0 }
  /** Field -> message map for showing validation errors next to inputs. */
  fieldErrors(): Record<string, string> {
    const out: Record<string, string> = {}
    for (const d of this.details) if (d.field && !(d.field in out)) out[d.field] = d.message
    return out
  }
}

let memoryToken: string | null = null
export function getToken(): string | null {
  if (memoryToken) return memoryToken
  try { memoryToken = sessionStorage.getItem(TOKEN_KEY) } catch { /* storage unavailable */ }
  return memoryToken
}
export function setToken(token: string | null): void {
  memoryToken = token
  try {
    if (token) sessionStorage.setItem(TOKEN_KEY, token)
    else sessionStorage.removeItem(TOKEN_KEY)
  } catch { /* storage unavailable: token stays in memory only */ }
}

let unauthorizedHandler: (() => void) | null = null
export function onUnauthorized(handler: (() => void) | null) { unauthorizedHandler = handler }

export type Params = Record<string, string | number | boolean | null | undefined | (string | number)[]>

export function buildQuery(params?: Params): string {
  if (!params) return ''
  const qs = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '') continue
    if (Array.isArray(value)) value.forEach(v => qs.append(key, String(v)))
    else qs.append(key, String(value))
  }
  const s = qs.toString()
  return s ? `?${s}` : ''
}

export async function parseError(res: Response): Promise<ApiError> {
  let body: unknown = null
  try { body = await res.json() } catch { /* not JSON */ }
  const err = (body as { error?: { code?: string; message?: string; details?: FieldIssue[]; request_id?: string } } | null)?.error
  if (err) return new ApiError(res.status, err.code ?? 'error', err.message ?? 'Request failed.', err.details ?? [], err.request_id ?? null)
  return new ApiError(res.status, 'http_error', `The server returned an unexpected response (HTTP ${res.status}).`)
}

const NETWORK_MESSAGE = 'Cannot reach the ReportX server. Check that the backend is running and try again.'

async function raw(method: string, path: string, opts: { params?: Params; body?: unknown; form?: FormData; auth?: boolean } = {}): Promise<Response> {
  const headers: Record<string, string> = { Accept: 'application/json' }
  const token = getToken()
  if (token && opts.auth !== false) headers.Authorization = `Bearer ${token}`
  let body: BodyInit | undefined
  if (opts.form) body = opts.form
  else if (opts.body !== undefined) { headers['Content-Type'] = 'application/json'; body = JSON.stringify(opts.body) }
  let res: Response
  try {
    res = await fetch(`${API_URL}${path}${buildQuery(opts.params)}`, { method, headers, body })
  } catch {
    throw new ApiError(0, 'network_error', NETWORK_MESSAGE)
  }
  if (!res.ok) {
    const err = await parseError(res)
    if (res.status === 401 && opts.auth !== false && token) unauthorizedHandler?.()
    throw err
  }
  return res
}

async function json<T>(method: string, path: string, opts?: Parameters<typeof raw>[2]): Promise<T> {
  const res = await raw(method, path, opts)
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}

export const api = {
  get: <T>(path: string, params?: Params) => json<T>('GET', path, { params }),
  post: <T>(path: string, body?: unknown, auth = true) => json<T>('POST', path, { body: body ?? {}, auth }),
  patch: <T>(path: string, body: unknown) => json<T>('PATCH', path, { body }),
  del: (path: string) => json<void>('DELETE', path),
  /** Authenticated download -> Blob (evidence files and report exports need the bearer token). */
  async blob(path: string, params?: Params): Promise<{ blob: Blob; filename: string | null }> {
    const res = await raw('GET', path, { params })
    const cd = res.headers.get('content-disposition') ?? ''
    const m = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(cd)
    return { blob: await res.blob(), filename: m ? decodeURIComponent(m[1]) : null }
  },
  /** Multipart upload with progress (fetch cannot report upload progress, so XHR is used). */
  upload<T>(path: string, form: FormData, onProgress?: (pct: number) => void, signal?: AbortSignal): Promise<T> {
    return new Promise<T>((resolve, reject) => {
      const xhr = new XMLHttpRequest()
      xhr.open('POST', `${API_URL}${path}`)
      const token = getToken()
      if (token) xhr.setRequestHeader('Authorization', `Bearer ${token}`)
      xhr.setRequestHeader('Accept', 'application/json')
      xhr.upload.onprogress = e => { if (e.lengthComputable && onProgress) onProgress(Math.round((e.loaded / e.total) * 100)) }
      xhr.onerror = () => reject(new ApiError(0, 'network_error', NETWORK_MESSAGE))
      xhr.onabort = () => reject(new ApiError(0, 'aborted', 'Upload cancelled.'))
      xhr.onload = () => {
        let body: unknown = null
        try { body = JSON.parse(xhr.responseText) } catch { /* ignore */ }
        if (xhr.status >= 200 && xhr.status < 300) return resolve(body as T)
        const err = (body as { error?: { code?: string; message?: string; details?: FieldIssue[]; request_id?: string } } | null)?.error
        if (xhr.status === 401 && token) unauthorizedHandler?.()
        reject(err
          ? new ApiError(xhr.status, err.code ?? 'error', err.message ?? 'Upload failed.', err.details ?? [], err.request_id ?? null)
          : new ApiError(xhr.status, 'http_error', `Upload failed (HTTP ${xhr.status}).`))
      }
      signal?.addEventListener('abort', () => xhr.abort())
      xhr.send(form)
    })
  },
}

/** Save a Blob through a temporary link (used for report exports and evidence downloads). */
export function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}
