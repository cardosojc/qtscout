// The API is served on the same origin under /api (next.config rewrites it to
// the API service). The browser sends the session cookie, which scripts can't
// read: there is no token for the client to manage.

/** Pages for someone who isn't signed in. */
export const PUBLIC_PAGES = ['/entrar', '/palavra-passe']

/**
 * Same-origin fetch to the API. Pass `/api/...` paths. Without a session (never
 * signed in, or expired) it goes to the login page, which comes back here.
 */
export async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const res = await fetch(path, { ...init, credentials: 'same-origin' })
  if (res.status === 401 && typeof window !== 'undefined') {
    const { pathname, search } = window.location
    if (!PUBLIC_PAGES.includes(pathname)) {
      window.location.replace(`/entrar?next=${encodeURIComponent(pathname + search)}`)
    }
  }
  return res
}

export class ApiError extends Error {
  status: number
  info: unknown
  constructor(status: number, message: string, info?: unknown) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.info = info
  }
}

/**
 * JSON GET helper used as the SWR fetcher. Resolves with the parsed body or
 * throws `ApiError` on a non-2xx response so SWR surfaces it as `error`.
 */
export async function apiGet<T>(path: string): Promise<T> {
  const res = await apiFetch(path)
  if (!res.ok) {
    const info = await res.json().catch(() => undefined)
    throw new ApiError(res.status, `GET ${path} failed (${res.status})`, info)
  }
  return res.json() as Promise<T>
}
