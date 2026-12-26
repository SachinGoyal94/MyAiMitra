import { NextRequest, NextResponse } from 'next/server'
import { BACKEND_URLS } from '@/config/backend_urls'
import { authHeaders, callBackend } from '@/lib/backend'

export async function GET(request: NextRequest, { params }: { params: Promise<{ username: string }> }) {
  const { username } = await params
  if (!username) {
    return NextResponse.json({ error: 'Username is required' }, { status: 400 })
  }
  return callBackend(
    `${BACKEND_URLS.PERSONA_FLOW}/get_user_id/${encodeURIComponent(username)}`,
    { method: 'GET', headers: authHeaders(request) },
    'User not found.'
  )
}
