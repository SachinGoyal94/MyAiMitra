import { redirect } from 'next/navigation'

// Redirect legacy route to the unified Database Chat studio.
export default function DatabaseChatRedirect() {
  redirect('/db-chat')
}
