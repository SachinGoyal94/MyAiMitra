// The login token the Chatbot issued (see src/app/page.tsx), kept in localStorage as part of "user".

interface StoredUser {
  username: string
  token?: string
  userId?: number
}

export function getAuthHeaders(): Record<string, string> {
  if (typeof window === 'undefined') return {}
  try {
    const user = JSON.parse(localStorage.getItem('user') || 'null') as StoredUser | null
    return user?.token ? { Authorization: `Bearer ${user.token}` } : {}
  } catch {
    return {}
  }
}
