import { NextRequest } from 'next/server'
import { BACKEND_URLS } from '@/config/backend_urls'
import { authHeaders, callBackend } from '@/lib/backend'

export async function GET(request: NextRequest, { params }: { params: Promise<{ userId: string }> }) {
  const { userId } = await params
  return callBackend(
    `${BACKEND_URLS.PERSONA_FLOW}/user/${encodeURIComponent(userId)}/characters`,
    { method: 'GET', headers: authHeaders(request) },
    'Failed to get characters.'
  )
}
