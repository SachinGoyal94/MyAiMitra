'use client'

import { useState, useEffect, useRef, useMemo, useCallback } from 'react'
import Link from 'next/link'
import {
  AlertTriangle,
  ArrowUp,
  Bot,
  Check,
  Copy,
  Loader2,
  LogIn,
  Plus,
  Search,
  Sparkles,
  Trash2,
  Users,
} from 'lucide-react'
import AppShell from '@/components/AppShell'
import MarkdownText from '@/components/MarkdownText'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { getAuthHeaders } from '@/lib/auth'

interface CharacterMessage {
  id?: number
  sender: 'user' | 'agent'
  message: string
  created_at: string
}

interface Persona {
  id: number
  character_name: string
  mode: string
  tone: string
  summary: string
  created_at: string
  message_count?: number
}

interface StoredUser {
  username: string
  token?: string
  userId?: number
}

const PRESET_TONES = [
  'neutral',
  'friendly',
  'professional',
  'casual',
  'humorous',
  'formal',
  'sarcastic',
  'enthusiastic',
  'calm',
]

export default function CharacterChat() {
  const [user, setUser] = useState<StoredUser | null>(null)
  const [isCheckingAuth, setIsCheckingAuth] = useState(true)
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [messages, setMessages] = useState<CharacterMessage[]>([])
  const [currentMessage, setCurrentMessage] = useState('')
  const [personas, setPersonas] = useState<Persona[]>([])
  const [selectedPersona, setSelectedPersona] = useState<Persona | null>(null)
  const [search, setSearch] = useState('')
  const [showCreatePersona, setShowCreatePersona] = useState(false)
  const [deleteConfirmOpen, setDeleteConfirmOpen] = useState(false)
  const [personaToDelete, setPersonaToDelete] = useState<Persona | null>(null)
  const [copiedIdx, setCopiedIdx] = useState<number | null>(null)
  const chatEndRef = useRef<HTMLDivElement>(null)

  const [mode, setMode] = useState<'auto' | 'custom'>('auto')
  const [characterName, setCharacterName] = useState('')
  const [customPrompt, setCustomPrompt] = useState('')
  const [tone, setTone] = useState('friendly')

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, isLoading])

  useEffect(() => {
    try {
      const saved = localStorage.getItem('user')
      if (saved) setUser(JSON.parse(saved) as StoredUser)
    } catch {
      localStorage.removeItem('user')
    } finally {
      setIsCheckingAuth(false)
    }
  }, [])

  const apiCall = useCallback(async (endpoint: string, options: RequestInit = {}) => {
    const response = await fetch(`/api${endpoint}`, {
      method: options.method || 'GET',
      headers: {
        'Content-Type': 'application/json',
        ...getAuthHeaders(),
        ...options.headers,
      },
      body: options.body,
    })
    if (!response.ok) {
      const data = await response.json().catch(() => ({}))
      throw new Error(data.error || data.detail || `HTTP ${response.status}`)
    }
    return response.json()
  }, [])

  const loadPersonas = useCallback(
    async (userId: number): Promise<Persona[]> => {
      try {
        const data = await apiCall(`/user/${userId}/characters`)
        const mapped: Persona[] = Array.isArray(data.characters)
          ? data.characters.map((p: Record<string, unknown>) => ({
              id: Number(p.persona_id ?? p.id),
              character_name: String(p.character_name ?? ''),
              mode: String(p.mode ?? 'auto'),
              tone: String(p.tone ?? 'neutral'),
              summary: String(p.summary ?? ''),
              created_at: String(p.created_at ?? ''),
              message_count: typeof p.message_count === 'number' ? p.message_count : undefined,
            }))
          : []
        setPersonas(mapped)
        return mapped
      } catch {
        setPersonas([])
        return []
      }
    },
    [apiCall]
  )

  useEffect(() => {
    if (!user?.token) return
    let cancelled = false
    const bootstrap = async () => {
      try {
        if (user.userId) {
          await loadPersonas(user.userId)
          return
        }
        const res = await apiCall(`/get_user_id/${encodeURIComponent(user.username)}`)
        if (cancelled) return
        if (res?.user_id) {
          const updated: StoredUser = { ...user, userId: Number(res.user_id) }
          setUser(updated)
          localStorage.setItem('user', JSON.stringify(updated))
          await loadPersonas(updated.userId!)
        } else {
          setError('User account not found. Please sign in again.')
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Failed to load account.')
        }
      }
    }
    bootstrap()
    return () => {
      cancelled = true
    }
  }, [user?.username, user?.token, user?.userId])

  useEffect(() => {
    if (!selectedPersona || !user?.userId || !user.token) return
    let cancelled = false
    apiCall(`/history/${user.userId}/${selectedPersona.id}`)
      .then((history) => {
        if (cancelled) return
        if (Array.isArray(history)) setMessages(history)
        else if (Array.isArray(history?.messages)) setMessages(history.messages)
        else setMessages([])
      })
      .catch(() => {
        if (!cancelled) setMessages([])
      })
    return () => {
      cancelled = true
    }
  }, [selectedPersona, user?.userId, user?.token, apiCall])

  const createPersona = async () => {
    if (!user || !characterName.trim()) return
    setIsLoading(true)
    setError(null)
    try {
      const formData = new FormData()
      formData.append('username', user.username)
      formData.append('mode', mode)
      formData.append('tone', tone.trim() || 'neutral')
      formData.append('character_name', characterName.trim())
      if (mode === 'custom') formData.append('custom_prompt', customPrompt.trim())

      const response = await fetch('/api/set_character', {
        method: 'POST',
        headers: getAuthHeaders(),
        body: formData,
      })
      if (!response.ok) {
        const data = await response.json().catch(() => ({}))
        throw new Error(data.error || data.detail || `Failed to create character (${response.status})`)
      }
      const data = await response.json()
      const newId = Number(data.character_id ?? data.persona_id)

      // Refresh from backend so auto-generated personality summary is loaded too.
      let nextSelected: Persona | null = null
      if (user.userId) {
        const refreshed = await loadPersonas(user.userId)
        nextSelected = refreshed.find((p) => p.id === newId) ?? null
      }
      if (!nextSelected) {
        nextSelected = {
          id: newId,
          character_name: data.character_name || characterName.trim(),
          mode,
          tone: data.tone || tone,
          summary: data.summary || (mode === 'custom' ? customPrompt.trim() : ''),
          created_at: new Date().toISOString(),
        }
        setPersonas((prev) => [nextSelected!, ...prev])
      }
      setSelectedPersona(nextSelected)
      setMessages([])
      setShowCreatePersona(false)
      setCharacterName('')
      setCustomPrompt('')
      setTone('friendly')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create character.')
    } finally {
      setIsLoading(false)
    }
  }

  const sendMessage = async () => {
    const text = currentMessage.trim()
    if (!text || !selectedPersona || !user?.userId || isLoading) return

    setIsLoading(true)
    setError(null)
    setCurrentMessage('')

    try {
      const formData = new FormData()
      formData.append('user_id', String(user.userId))
      formData.append('persona_id', String(selectedPersona.id))
      formData.append('user_message', text)
      formData.append('max_history', '15')

      const response = await fetch('/api/chat', {
        method: 'POST',
        headers: getAuthHeaders(),
        body: formData,
      })
      if (!response.ok) {
        const data = await response.json().catch(() => ({}))
        throw new Error(data.error || data.detail || `Failed to send message (${response.status})`)
      }
      const data = await response.json()
      const now = new Date().toISOString()
      setMessages((prev) => [
        ...prev,
        { sender: 'user', message: text, created_at: now },
        { sender: 'agent', message: String(data.response ?? ''), created_at: now },
      ])
    } catch (err) {
      setCurrentMessage(text)
      setError(err instanceof Error ? err.message : 'Failed to send message.')
    } finally {
      setIsLoading(false)
    }
  }

  const confirmDelete = async () => {
    if (!personaToDelete || !user?.userId) return
    const targetId = personaToDelete.id
    setDeleteConfirmOpen(false)
    setPersonaToDelete(null)
    try {
      const formData = new FormData()
      formData.append('user_id', String(user.userId))
      const response = await fetch(`/api/character/${targetId}`, {
        method: 'DELETE',
        headers: getAuthHeaders(),
        body: formData,
      })
      if (!response.ok) {
        const data = await response.json().catch(() => ({}))
        throw new Error(data.error || data.detail || `Failed to delete character (${response.status})`)
      }
      setPersonas((prev) => prev.filter((p) => p.id !== targetId))
      if (selectedPersona?.id === targetId) {
        setSelectedPersona(null)
        setMessages([])
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete character.')
    }
  }

  const handleCopy = async (idx: number, text: string) => {
    try {
      await navigator.clipboard.writeText(text)
      setCopiedIdx(idx)
      setTimeout(() => setCopiedIdx((curr) => (curr === idx ? null : curr)), 1800)
    } catch {
      // ignore
    }
  }

  const filteredPersonas = useMemo(() => {
    const q = search.trim().toLowerCase()
    if (!q) return personas
    return personas.filter(
      (p) => p.character_name.toLowerCase().includes(q) || p.tone.toLowerCase().includes(q)
    )
  }, [personas, search])

  if (isCheckingAuth) {
    return (
      <AppShell title="Character Chat" subtitle="Build and talk with persistent AI personas" fullHeight>
        <div className="flex h-full items-center justify-center">
          <Loader2 className="h-5 w-5 animate-spin text-violet-400" />
        </div>
      </AppShell>
    )
  }

  if (!user || !user.token) {
    return (
      <AppShell title="Character Chat" subtitle="Build and talk with persistent AI personas" fullHeight>
        <div className="flex h-full items-center justify-center p-6">
          <div className="max-w-md rounded-2xl border border-white/[0.08] bg-[#111114] p-8 text-center">
            <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-2xl border border-violet-500/20 bg-violet-500/10">
              <Users className="h-5 w-5 text-violet-400" />
            </div>
            <h2 className="text-lg font-semibold text-white">Sign in to use Character Chat</h2>
            <p className="mt-2 text-sm text-zinc-400">
              Characters and their conversations are saved directly to your account in the database.
              Demo accounts do not have a server session.
            </p>
            <Link href="/" className="mt-6 inline-block">
              <Button className="bg-indigo-600 text-white hover:bg-indigo-500">
                <LogIn className="mr-2 h-4 w-4" />
                Go to Sign In
              </Button>
            </Link>
          </div>
        </div>
      </AppShell>
    )
  }

  return (
    <AppShell
      title="Character Chat"
      subtitle="Create custom personas with persistent memory"
      fullHeight
      actions={
        <Button
          size="sm"
          onClick={() => {
            setError(null)
            setShowCreatePersona(true)
          }}
          className="h-8 gap-1.5 bg-indigo-600 text-xs text-white hover:bg-indigo-500"
        >
          <Plus className="h-3.5 w-3.5" />
          New Character
        </Button>
      }
    >
      <div className="flex h-full flex-col lg:flex-row">
        {/* Persona List Rail */}
        <aside className="flex max-h-56 shrink-0 flex-col border-b border-white/[0.07] bg-[#0c0c0f] lg:max-h-none lg:w-72 lg:border-b-0 lg:border-r">
          <div className="p-3">
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-zinc-500" />
              <Input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Filter characters..."
                className="h-8 border-white/[0.08] bg-[#141418] pl-8 text-xs text-white placeholder:text-zinc-500"
              />
            </div>
          </div>

          <div className="flex-1 space-y-1 overflow-y-auto px-2 pb-3">
            {filteredPersonas.length === 0 ? (
              <div className="px-3 py-8 text-center text-xs text-zinc-500">
                {personas.length === 0 ? 'No characters yet. Create one to start.' : 'No matches.'}
              </div>
            ) : (
              filteredPersonas.map((persona) => {
                const active = selectedPersona?.id === persona.id
                return (
                  <div
                    key={persona.id}
                    onClick={() => setSelectedPersona(persona)}
                    className={`group flex cursor-pointer items-start gap-2.5 rounded-xl border p-2.5 transition-colors ${
                      active
                        ? 'border-violet-500/40 bg-violet-500/10'
                        : 'border-transparent hover:border-white/[0.06] hover:bg-white/[0.03]'
                    }`}
                  >
                    <div
                      className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-sm font-semibold ${
                        active
                          ? 'bg-violet-500/25 text-violet-200 ring-1 ring-violet-500/40'
                          : 'bg-white/[0.06] text-zinc-200'
                      }`}
                    >
                      {persona.character_name.charAt(0).toUpperCase()}
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium text-white">
                        {persona.character_name}
                      </p>
                      <div className="mt-0.5 flex items-center gap-1.5 text-[11px] text-zinc-500">
                        <span className="capitalize">{persona.tone}</span>
                        <span>•</span>
                        <span className="capitalize">{persona.mode}</span>
                        {typeof persona.message_count === 'number' && (
                          <>
                            <span>•</span>
                            <span>{persona.message_count}</span>
                          </>
                        )}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation()
                        setPersonaToDelete(persona)
                        setDeleteConfirmOpen(true)
                      }}
                      aria-label={`Delete ${persona.character_name}`}
                      className="shrink-0 rounded p-1 text-zinc-500 opacity-0 transition-opacity hover:bg-red-500/10 hover:text-red-400 group-hover:opacity-100"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                )
              })
            )}
          </div>
        </aside>

        {/* Conversation Panel */}
        <div className="flex min-h-0 flex-1 flex-col">
          {selectedPersona ? (
            <>
              <div className="flex items-center justify-between gap-3 border-b border-white/[0.06] bg-[#0b0b0e] px-5 py-3">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <h2 className="truncate text-sm font-semibold text-white">
                      {selectedPersona.character_name}
                    </h2>
                    <Badge className="border-violet-500/25 bg-violet-500/10 text-[10px] capitalize text-violet-300 hover:bg-violet-500/10">
                      {selectedPersona.tone}
                    </Badge>
                  </div>
                  {selectedPersona.summary && (
                    <p className="mt-0.5 line-clamp-1 text-xs text-zinc-500">
                      {selectedPersona.summary}
                    </p>
                  )}
                </div>
              </div>

              <div className="flex-1 overflow-y-auto px-4 py-6 lg:px-6">
                <div className="mx-auto max-w-3xl space-y-6">
                  {messages.length === 0 ? (
                    <div className="py-16 text-center">
                      <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-2xl border border-violet-500/20 bg-violet-500/10">
                        <Bot className="h-5 w-5 text-violet-400" />
                      </div>
                      <p className="text-sm font-medium text-white">
                        Say hello to {selectedPersona.character_name}
                      </p>
                      <p className="mt-1 text-xs text-zinc-500">
                        Replies stay in character using your persona profile and message history.
                      </p>
                    </div>
                  ) : (
                    messages.map((msg, idx) =>
                      msg.sender === 'user' ? (
                        <div key={`${msg.created_at}-${idx}`} className="flex justify-end">
                          <div className="max-w-[85%] rounded-2xl rounded-tr-sm border border-indigo-500/25 bg-indigo-600/20 px-4 py-2.5 text-sm leading-relaxed text-zinc-100">
                            <p className="whitespace-pre-wrap break-words">{msg.message}</p>
                          </div>
                        </div>
                      ) : (
                        <div key={`${msg.created_at}-${idx}`} className="group flex items-start gap-3">
                          <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-violet-500/20 bg-violet-500/10 text-xs font-semibold text-violet-300">
                            {selectedPersona.character_name.charAt(0).toUpperCase()}
                          </div>
                          <div className="min-w-0 flex-1">
                            <div className="mb-1 flex items-center gap-2 text-xs text-zinc-500">
                              <span className="font-medium text-zinc-300">
                                {selectedPersona.character_name}
                              </span>
                              <span>
                                {new Date(msg.created_at).toLocaleTimeString([], {
                                  hour: '2-digit',
                                  minute: '2-digit',
                                })}
                              </span>
                            </div>
                            <MarkdownText content={msg.message} />
                            <button
                              type="button"
                              onClick={() => handleCopy(idx, msg.message)}
                              className="mt-1.5 inline-flex items-center gap-1 rounded px-2 py-0.5 text-[11px] text-zinc-500 opacity-0 transition-opacity hover:bg-white/[0.06] hover:text-zinc-200 group-hover:opacity-100"
                            >
                              {copiedIdx === idx ? (
                                <>
                                  <Check className="h-3 w-3 text-emerald-400" />
                                  Copied
                                </>
                              ) : (
                                <>
                                  <Copy className="h-3 w-3" />
                                  Copy
                                </>
                              )}
                            </button>
                          </div>
                        </div>
                      )
                    )
                  )}
                  {isLoading && (
                    <div className="flex items-center gap-2.5 text-xs text-zinc-400">
                      <Loader2 className="h-3.5 w-3.5 animate-spin text-violet-400" />
                      {selectedPersona.character_name} is replying...
                    </div>
                  )}
                  <div ref={chatEndRef} />
                </div>
              </div>

              <div className="shrink-0 border-t border-white/[0.06] bg-[#09090b]/90 px-4 py-3.5 lg:px-6">
                <div className="mx-auto max-w-3xl">
                  {error && (
                    <div className="mb-2.5 rounded-lg border border-red-500/25 bg-red-500/10 px-3 py-2 text-xs text-red-300">
                      {error}
                    </div>
                  )}
                  <div className="flex items-end gap-2 rounded-2xl border border-white/[0.1] bg-[#111114] p-2 focus-within:border-violet-500/50">
                    <Textarea
                      value={currentMessage}
                      onChange={(e) => setCurrentMessage(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' && !e.shiftKey) {
                          e.preventDefault()
                          sendMessage()
                        }
                      }}
                      rows={1}
                      placeholder={`Message ${selectedPersona.character_name}...`}
                      className="max-h-36 min-h-[40px] flex-1 resize-none border-0 bg-transparent px-2.5 py-2 text-sm text-white shadow-none placeholder:text-zinc-500 focus-visible:ring-0"
                    />
                    <Button
                      size="icon"
                      onClick={sendMessage}
                      disabled={isLoading || !currentMessage.trim()}
                      className="h-8 w-8 shrink-0 rounded-lg bg-violet-600 text-white hover:bg-violet-500 disabled:bg-white/[0.08] disabled:text-zinc-500"
                    >
                      {isLoading ? (
                        <Loader2 className="h-4 w-4 animate-spin" />
                      ) : (
                        <ArrowUp className="h-4 w-4" />
                      )}
                    </Button>
                  </div>
                </div>
              </div>
            </>
          ) : (
            <div className="flex flex-1 items-center justify-center p-6 text-center">
              <div className="max-w-sm">
                <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-2xl border border-white/[0.08] bg-[#111114]">
                  <Sparkles className="h-5 w-5 text-violet-400" />
                </div>
                <h2 className="text-base font-semibold text-white">Select or create a character</h2>
                <p className="mt-1.5 text-sm text-zinc-400">
                  Pick a persona on the left, or spin up a new one with an auto-generated or custom backstory.
                </p>
                <Button
                  size="sm"
                  onClick={() => setShowCreatePersona(true)}
                  className="mt-5 bg-indigo-600 text-white hover:bg-indigo-500"
                >
                  <Plus className="mr-1.5 h-3.5 w-3.5" />
                  Create Character
                </Button>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Create Character Dialog */}
      <Dialog open={showCreatePersona} onOpenChange={setShowCreatePersona}>
        <DialogContent className="border-white/[0.1] bg-[#111114] text-zinc-100 sm:max-w-lg">
          <DialogHeader>
            <DialogTitle className="text-white">Create Character</DialogTitle>
            <DialogDescription className="text-zinc-400">
              Use Auto mode to generate a profile from a name, or Custom mode for full control.
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-4 py-2">
            <div className="grid grid-cols-2 rounded-lg border border-white/[0.07] bg-[#09090b] p-1">
              <button
                type="button"
                onClick={() => setMode('auto')}
                className={`rounded-md py-1.5 text-xs font-medium transition-colors ${
                  mode === 'auto' ? 'bg-white/[0.1] text-white' : 'text-zinc-400 hover:text-zinc-200'
                }`}
              >
                Auto Profile
              </button>
              <button
                type="button"
                onClick={() => setMode('custom')}
                className={`rounded-md py-1.5 text-xs font-medium transition-colors ${
                  mode === 'custom' ? 'bg-white/[0.1] text-white' : 'text-zinc-400 hover:text-zinc-200'
                }`}
              >
                Custom Prompt
              </button>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="char-name" className="text-xs text-zinc-300">
                Character Name
              </Label>
              <Input
                id="char-name"
                value={characterName}
                onChange={(e) => setCharacterName(e.target.value)}
                placeholder={mode === 'auto' ? 'e.g., Ada Lovelace, Sherlock Holmes' : 'e.g., Senior Code Reviewer'}
                className="border-white/[0.1] bg-[#09090b] text-white placeholder:text-zinc-600"
              />
            </div>

            {mode === 'custom' && (
              <div className="space-y-1.5">
                <Label htmlFor="char-prompt" className="text-xs text-zinc-300">
                  Personality & Instructions
                </Label>
                <Textarea
                  id="char-prompt"
                  value={customPrompt}
                  onChange={(e) => setCustomPrompt(e.target.value)}
                  rows={4}
                  placeholder="Describe background, expertise, speaking style, and boundaries..."
                  className="border-white/[0.1] bg-[#09090b] text-white placeholder:text-zinc-600"
                />
              </div>
            )}

            <div className="space-y-2">
              <Label htmlFor="char-tone" className="text-xs text-zinc-300">
                Tone
              </Label>
              <Input
                id="char-tone"
                value={tone}
                onChange={(e) => setTone(e.target.value)}
                placeholder="Type any tone or select below..."
                className="h-9 border-white/[0.1] bg-[#09090b] text-sm text-white placeholder:text-zinc-600"
              />
              <div className="flex flex-wrap gap-1.5">
                {PRESET_TONES.map((preset) => (
                  <button
                    key={preset}
                    type="button"
                    onClick={() => setTone(preset)}
                    className={`rounded-full border px-2.5 py-1 text-[11px] capitalize transition-colors ${
                      tone === preset
                        ? 'border-violet-500/50 bg-violet-500/20 text-violet-200'
                        : 'border-white/[0.08] bg-white/[0.02] text-zinc-400 hover:text-zinc-200'
                    }`}
                  >
                    {preset}
                  </button>
                ))}
              </div>
            </div>

            {error && (
              <div className="rounded-lg border border-red-500/25 bg-red-500/10 px-3 py-2 text-xs text-red-300">
                {error}
              </div>
            )}
          </div>

          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setShowCreatePersona(false)}
              className="border-white/[0.1] bg-transparent text-zinc-300 hover:bg-white/[0.05]"
            >
              Cancel
            </Button>
            <Button
              onClick={createPersona}
              disabled={isLoading || !characterName.trim() || (mode === 'custom' && !customPrompt.trim())}
              className="bg-indigo-600 text-white hover:bg-indigo-500"
            >
              {isLoading ? (
                <Loader2 className="mr-1.5 h-4 w-4 animate-spin" />
              ) : (
                <Sparkles className="mr-1.5 h-4 w-4" />
              )}
              Create
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Delete Confirmation Dialog */}
      <Dialog open={deleteConfirmOpen} onOpenChange={setDeleteConfirmOpen}>
        <DialogContent className="border-white/[0.1] bg-[#111114] text-zinc-100 sm:max-w-md">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2 text-red-400">
              <AlertTriangle className="h-4 w-4" />
              Delete Character
            </DialogTitle>
            <DialogDescription className="text-zinc-400">
              Delete <strong className="text-white">{personaToDelete?.character_name}</strong> and
              all messages with them? This cannot be undone.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setDeleteConfirmOpen(false)}
              className="border-white/[0.1] bg-transparent text-zinc-300 hover:bg-white/[0.05]"
            >
              Cancel
            </Button>
            <Button variant="destructive" onClick={confirmDelete}>
              <Trash2 className="mr-1.5 h-3.5 w-3.5" />
              Delete
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </AppShell>
  )
}
