import { NextRequest } from 'next/server'
import { BACKEND_URLS } from '@/config/backend_urls'
import { authHeaders, callBackend } from '@/lib/backend'

export async function GET(
  request: NextRequest,
  { params }: { params: Promise<{ userId: string; personaId: string }> }
) {
  const { userId, personaId } = await params
  return callBackend(
    `${BACKEND_URLS.PERSONA_FLOW}/history/${encodeURIComponent(userId)}/${encodeURIComponent(personaId)}`,
    { method: 'GET', headers: authHeaders(request) },
    'Failed to get history.'
  )
}
