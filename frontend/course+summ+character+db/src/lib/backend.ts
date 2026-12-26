import { NextRequest, NextResponse } from 'next/server'

// How long a route waits for a Python backend. Model answers take a while; a hung backend should not
// hold the visitor's request open forever.
export const BACKEND_TIMEOUT_MS = 60_000

/** The visitor's login token, when they have one: the backends check it when AUTH_REQUIRED is on. */
export function authHeaders(request: NextRequest): Record<string, string> {
  const authorization = request.headers.get('authorization')
  return authorization ? { Authorization: authorization } : {}
}

/** Calls a backend and turns its answer into the response of an API route. */
export async function callBackend(url: string, init: RequestInit, failureMessage: string): Promise<NextResponse> {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), BACKEND_TIMEOUT_MS)
  try {
    const response = await fetch(url, { ...init, signal: controller.signal })
    const data = await response.json().catch(() => ({}))
    if (response.ok) return NextResponse.json(data)

    const detail = data.detail
    const message =
      (typeof detail === 'string' && detail) || data.error || `${failureMessage} (${response.status})`
    return NextResponse.json({ error: message }, { status: response.status })
  } catch (error) {
    const timedOut = error instanceof Error && error.name === 'AbortError'
    return NextResponse.json(
      { error: timedOut ? 'The backend took too long to answer. Please try again.' : `${failureMessage} The backend may be unavailable.` },
      { status: timedOut ? 504 : 503 }
    )
  } finally {
    clearTimeout(timer)
  }
}
