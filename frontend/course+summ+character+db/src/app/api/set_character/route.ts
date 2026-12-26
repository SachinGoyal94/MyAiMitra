import { NextRequest } from 'next/server'
import { BACKEND_URLS } from '@/config/backend_urls'
import { authHeaders, callBackend } from '@/lib/backend'

export async function POST(request: NextRequest) {
  const formData = await request.formData()
  return callBackend(
    `${BACKEND_URLS.PERSONA_FLOW}/set_character/`,
    { method: 'POST', body: formData, headers: authHeaders(request) },
    'Failed to create character.'
  )
}
