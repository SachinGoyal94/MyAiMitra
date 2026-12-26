import { NextRequest } from 'next/server'
import { BACKEND_URLS } from '@/config/backend_urls'
import { authHeaders, callBackend } from '@/lib/backend'

export async function DELETE(request: NextRequest, { params }: { params: Promise<{ personaId: string }> }) {
  const { personaId } = await params
  const formData = await request.formData()
  return callBackend(
    `${BACKEND_URLS.PERSONA_FLOW}/character/${encodeURIComponent(personaId)}`,
    { method: 'DELETE', body: formData, headers: authHeaders(request) },
    'Failed to delete character.'
  )
}
