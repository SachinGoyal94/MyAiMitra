'use client'

import { useState, useEffect, useRef, useMemo } from 'react'
import {
  ArrowUp,
  Bot,
  Check,
  Clock,
  Copy,
  History,
  Loader2,
  Search,
  SlidersHorizontal,
  Sparkles,
  Trash2,
} from 'lucide-react'
import { BACKEND_URLS } from '@/config/backend_urls'
import AppShell from '@/components/AppShell'
import AuthSection from '@/components/home/AuthSection'
import MarkdownText from '@/components/MarkdownText'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from '@/components/ui/sheet'
import { Switch } from '@/components/ui/switch'
import { Textarea } from '@/components/ui/textarea'

interface ChatMessage {
  id: number
  question: string
  answer: string
  engine?: string
  timestamp?: string
  created_at?: string
}

interface StoredUser {
  username: string
  token?: string
  userId?: number
}

// Fallback until GET /models responds from the Chatbot backend.
const DEFAULT_ENGINES = [
  'gemini-3.1-flash-lite-preview',
  'gemini-2.5-flash-lite',
  'openai/gpt-oss-20b',
  'openai/gpt-oss-120b',
]

const STARTER_PROMPTS = [
  'Explain SQL indexing with a short example',
  'Compare REST vs GraphQL in a quick table',
  'Help me plan a 4-week study roadmap for Python',
  'Draft a concise launch note for an AI side project',
]

const DEMO_HISTORY: ChatMessage[] = [
  {
    id: 1,
    question: 'What can I do inside AI Mitra?',
    answer:
      'You can switch between live **Gemini** and **GPT-OSS** models right here, build custom personas in **Character Chat**, generate full syllabi in **Course Guidance**, summarize URLs or YouTube videos in **Summarizer**, run safe read-only queries in **Database Chat**, and turn logic into diagrams in **Flowchart Maker**.',
    engine: 'gemini-3.1-flash-lite-preview',
    timestamp: new Date(Date.now() - 1800000).toISOString(),
  },
]

function formatEngineLabel(engine?: string): string {
  if (!engine) return 'AI'
  if (engine.startsWith('openai/')) return engine.replace('openai/', '')
  return engine
}

function stripMarkdown(text: string): string {
  return (text || '')
    .replace(/```[\s\S]*?```/g, ' [code] ')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/\*\*([^*]+)\*\*/g, '$1')
    .replace(/__([^_]+)__/g, '$1')
    .replace(/\*([^*\n]+)\*/g, '$1')
    .replace(/^#{1,4}\s+/gm, '')
    .replace(/^>\s?/gm, '')
    .replace(/\s+/g, ' ')
    .trim()
}

function getMessageTime(chat: ChatMessage): string {
  const raw = chat.timestamp || chat.created_at
  if (!raw) return ''
  const date = new Date(raw)
  return Number.isNaN(date.getTime())
    ? ''
    : date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}

export default function Home() {
  const [user, setUser] = useState<StoredUser | null>(null)
  const [hydrated, setHydrated] = useState(false)
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [chatHistory, setChatHistory] = useState<ChatMessage[]>([])
  const [currentMessage, setCurrentMessage] = useState('')
  const [selectedEngine, setSelectedEngine] = useState(DEFAULT_ENGINES[0])
  const [engines, setEngines] = useState<string[]>(DEFAULT_ENGINES)
  const [useHistory, setUseHistory] = useState(true)
  const [maxHistory, setMaxHistory] = useState(10)
  const [mockMode, setMockMode] = useState(false)
  const [historyOpen, setHistoryOpen] = useState(false)
  const [historySearch, setHistorySearch] = useState('')
  const [copiedId, setCopiedId] = useState<number | null>(null)
  const chatEndRef = useRef<HTMLDivElement>(null)

  const API_BASE = BACKEND_URLS.MAIN_APP

  // Restore session once on mount
  useEffect(() => {
    try {
      const saved = localStorage.getItem('user')
      if (saved) {
        const parsed = JSON.parse(saved) as StoredUser
        setUser(parsed)
        if (!parsed.token) {
          setMockMode(true)
          setChatHistory(DEMO_HISTORY)
        }
      }
    } catch {
      localStorage.removeItem('user')
    } finally {
      setHydrated(true)
    }
  }, [])

  // Load live model list from backend
  useEffect(() => {
    if (!API_BASE) return
    const controller = new AbortController()
    fetch(`${API_BASE}/models`, { signal: controller.signal })
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        const models = Array.isArray(data?.models)
          ? data.models.filter((m: unknown): m is string => typeof m === 'string')
          : []
        if (models.length > 0) {
          setEngines(models)
          setSelectedEngine((curr) => (models.includes(curr) ? curr : models[0]))
        }
      })
      .catch(() => {
        // Keep fallback list when backend is offline
      })
    return () => controller.abort()
  }, [API_BASE])

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [chatHistory, isLoading])

  const apiCall = async (endpoint: string, options: RequestInit = {}, tokenOverride?: string) => {
    const token = tokenOverride ?? user?.token
    const response = await fetch(`${API_BASE}${endpoint}`, {
      ...options,
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...options.headers,
      },
    })
    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}))
      throw new Error(errorData.detail || errorData.error || `HTTP ${response.status}`)
    }
    return response.json()
  }

  // Load real history only when authenticated with a token
  useEffect(() => {
    if (!user?.token || mockMode) return
    let cancelled = false
    apiCall('/history', {}, user.token)
      .then((rows) => {
        if (!cancelled && Array.isArray(rows)) {
          // Backend returns newest-first; display chronologically in chat stream
          setChatHistory([...rows].reverse())
        }
      })
      .catch(() => {
        // Keep empty stream quietly if backend wakes slowly
      })
    return () => {
      cancelled = true
    }
  }, [user?.token, mockMode])

  const handleLogin = async (username: string, password: string) => {
    const trimmed = username.trim()
    if (!trimmed || !password) {
      setError('Please enter both username and password.')
      return
    }
    setIsLoading(true)
    setError(null)
    try {
      const formData = new FormData()
      formData.append('username', trimmed)
      formData.append('password', password)
      formData.append('grant_type', 'password')

      const response = await fetch(`${API_BASE}/token`, {
        method: 'POST',
        body: formData,
      })
      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}))
        setError(errorData.detail || `Login failed (${response.status}).`)
        return
      }
      const data = await response.json()
      const nextUser: StoredUser = { username: trimmed, token: data.access_token }
      setMockMode(false)
      setUser(nextUser)
      localStorage.setItem('user', JSON.stringify(nextUser))
    } catch (err) {
      setError(
        err instanceof Error
          ? `${err.message}. Check your connection or explore in Demo Mode.`
          : 'Unable to reach the authentication service.'
      )
    } finally {
      setIsLoading(false)
    }
  }

  const handleRegister = async (username: string, password: string) => {
    const trimmed = username.trim()
    if (!trimmed || !password) {
      setError('Please enter both username and password.')
      return
    }
    setIsLoading(true)
    setError(null)
    try {
      await apiCall('/register', {
        method: 'POST',
        body: JSON.stringify({ username: trimmed, password }),
      })
      await handleLogin(trimmed, password)
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Registration failed. Try Demo Mode if the backend is unavailable.'
      )
      setIsLoading(false)
    }
  }

  const handleMockLogin = () => {
    const demoUser: StoredUser = { username: 'Demo User' }
    setUser(demoUser)
    setMockMode(true)
    setError(null)
    setChatHistory(DEMO_HISTORY)
    localStorage.setItem('user', JSON.stringify(demoUser))
  }

  const handleLogout = () => {
    setUser(null)
    setMockMode(false)
    setChatHistory([])
    setError(null)
    localStorage.removeItem('user')
  }

  const handleSendMessage = async (promptOverride?: string) => {
    const question = (promptOverride ?? currentMessage).trim()
    if (!question || !user || isLoading) return

    setIsLoading(true)
    setError(null)
    setCurrentMessage('')

    try {
      let answerText = ''
      if (mockMode) {
        await new Promise((resolve) => setTimeout(resolve, 650))
        answerText = `**Demo response** from \`${selectedEngine}\`.\n\nYou asked:\n> ${question}\n\nSign in with an account connected to the live Chatbot backend to get real AI replies and persistent TiDB chat history.`
      } else {
        const data = await apiCall('/ask', {
          method: 'POST',
          body: JSON.stringify({
            question,
            engine: selectedEngine,
            use_history: useHistory,
            max_history: maxHistory,
          }),
        })
        answerText = data.answer || data.response || 'No response received.'
      }

      setChatHistory((prev) => [
        ...prev,
        {
          id: Date.now(),
          question,
          answer: answerText,
          engine: selectedEngine,
          timestamp: new Date().toISOString(),
        },
      ])
    } catch (err) {
      setCurrentMessage(question)
      setError(err instanceof Error ? err.message : 'Failed to send message.')
    } finally {
      setIsLoading(false)
    }
  }

  const deleteHistory = async () => {
    if (!user) return
    if (mockMode) {
      setChatHistory([])
      return
    }
    try {
      await apiCall('/history', { method: 'DELETE' })
      setChatHistory([])
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to clear history.')
    }
  }

  const deleteSpecificChat = async (chatId: number) => {
    if (!user) return
    if (mockMode) {
      setChatHistory((prev) => prev.filter((item) => item.id !== chatId))
      return
    }
    try {
      await apiCall(`/history/${chatId}`, { method: 'DELETE' })
      setChatHistory((prev) => prev.filter((item) => item.id !== chatId))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete message.')
    }
  }

  const handleCopy = async (id: number, text: string) => {
    try {
      await navigator.clipboard.writeText(text)
      setCopiedId(id)
      setTimeout(() => setCopiedId((prev) => (prev === id ? null : prev)), 1800)
    } catch {
      // ignore
    }
  }

  const filteredHistory = useMemo(() => {
    const q = historySearch.trim().toLowerCase()
    const newestFirst = [...chatHistory].reverse()
    if (!q) return newestFirst
    return newestFirst.filter(
      (item) =>
        item.question?.toLowerCase().includes(q) || item.answer?.toLowerCase().includes(q)
    )
  }, [chatHistory, historySearch])

  if (!hydrated) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#09090b] text-zinc-400">
        <Loader2 className="h-5 w-5 animate-spin text-indigo-400" />
      </div>
    )
  }

  if (!user) {
    return (
      <AuthSection
        onLogin={handleLogin}
        onRegister={handleRegister}
        onMockLogin={handleMockLogin}
        onClearError={() => setError(null)}
        isLoading={isLoading}
        error={error}
      />
    )
  }

  return (
    <AppShell
      title="AI Chat"
      subtitle="Multi-model assistant with saved conversation history"
      fullHeight
      isDemo={mockMode}
      onLogout={handleLogout}
      badge={
        mockMode ? (
          <Badge className="border-amber-500/25 bg-amber-500/10 text-[11px] font-medium text-amber-300 hover:bg-amber-500/10">
            Demo
          </Badge>
        ) : (
          <Badge className="border-emerald-500/25 bg-emerald-500/10 text-[11px] font-medium text-emerald-300 hover:bg-emerald-500/10">
            Live
          </Badge>
        )
      }
      actions={
        <Sheet open={historyOpen} onOpenChange={setHistoryOpen}>
          <SheetTrigger asChild>
            <Button
              variant="outline"
              size="sm"
              className="h-8 gap-1.5 border-white/[0.1] bg-white/[0.03] text-xs text-zinc-200 hover:bg-white/[0.07]"
            >
              <History className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">History</span>
              <span className="rounded bg-white/[0.08] px-1.5 py-0.5 font-mono text-[10px] text-zinc-300">
                {chatHistory.length}
              </span>
            </Button>
          </SheetTrigger>
          <SheetContent className="flex w-full flex-col border-white/[0.08] bg-[#0d0d10] p-0 sm:max-w-sm">
            <SheetHeader className="border-b border-white/[0.07] px-4 py-3.5">
              <div className="flex items-center justify-between pr-6">
                <SheetTitle className="text-sm font-semibold text-white">Saved History</SheetTitle>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={deleteHistory}
                  disabled={chatHistory.length === 0}
                  className="h-7 gap-1 text-xs text-zinc-400 hover:bg-red-500/10 hover:text-red-400"
                >
                  <Trash2 className="h-3 w-3" />
                  Clear all
                </Button>
              </div>
              <div className="relative mt-2">
                <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-zinc-500" />
                <Input
                  value={historySearch}
                  onChange={(e) => setHistorySearch(e.target.value)}
                  placeholder="Search messages..."
                  className="h-8 border-white/[0.08] bg-[#09090b] pl-8 text-xs text-white placeholder:text-zinc-500"
                />
              </div>
            </SheetHeader>
            <div className="flex-1 space-y-2 overflow-y-auto p-3">
              {filteredHistory.length === 0 ? (
                <div className="py-12 text-center text-xs text-zinc-500">
                  <Clock className="mx-auto mb-2 h-6 w-6 opacity-40" />
                  No matching messages
                </div>
              ) : (
                filteredHistory.map((item) => (
                  <div
                    key={item.id}
                    className="group rounded-lg border border-white/[0.07] bg-white/[0.02] p-3 transition-colors hover:border-white/[0.12] hover:bg-white/[0.04]"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <p className="line-clamp-2 text-xs font-medium text-zinc-100">
                        {item.question}
                      </p>
                      <button
                        type="button"
                        onClick={() => deleteSpecificChat(item.id)}
                        aria-label="Delete exchange"
                        className="shrink-0 rounded p-1 text-zinc-500 opacity-0 transition-opacity hover:bg-red-500/10 hover:text-red-400 group-hover:opacity-100"
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </div>
                    <p className="mt-1 line-clamp-2 text-[11px] text-zinc-500">
                      {stripMarkdown(item.answer)}
                    </p>
                    <div className="mt-2 flex items-center justify-between text-[10px] text-zinc-500">
                      <span className="font-mono">{formatEngineLabel(item.engine)}</span>
                      <span>{getMessageTime(item)}</span>
                    </div>
                  </div>
                ))
              )}
            </div>
          </SheetContent>
        </Sheet>
      }
    >
      <div className="flex h-full flex-col">
        {/* Scrollable Chat Stream */}
        <div className="flex-1 overflow-y-auto">
          <div className="mx-auto flex min-h-full max-w-3xl flex-col px-4 py-6 lg:px-6">
            {chatHistory.length === 0 ? (
              <div className="my-auto py-12 text-center">
                <div className="mx-auto mb-5 flex h-12 w-12 items-center justify-center rounded-2xl border border-indigo-500/20 bg-indigo-500/10">
                  <Sparkles className="h-5 w-5 text-indigo-400" />
                </div>
                <h2 className="text-xl font-semibold tracking-tight text-white">
                  What are we working on, {user.username}?
                </h2>
                <p className="mx-auto mt-2 max-w-md text-sm text-zinc-400">
                  Ask anything below, or pick a prompt to get started. Context history is{' '}
                  {useHistory ? `on (last ${maxHistory} turns)` : 'turned off'}.
                </p>

                <div className="mx-auto mt-8 grid max-w-2xl grid-cols-1 gap-2.5 text-left sm:grid-cols-2">
                  {STARTER_PROMPTS.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => handleSendMessage(prompt)}
                      className="rounded-xl border border-white/[0.08] bg-white/[0.025] px-4 py-3 text-sm text-zinc-300 transition-colors hover:border-indigo-500/40 hover:bg-white/[0.05] hover:text-white"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <div className="space-y-7 pb-4">
                {chatHistory.map((chat) => (
                  <article key={chat.id} className="group space-y-4">
                    {/* User Message */}
                    <div className="flex justify-end">
                      <div className="max-w-[85%] rounded-2xl rounded-tr-sm border border-indigo-500/25 bg-indigo-600/20 px-4 py-2.5 text-sm leading-relaxed text-zinc-100">
                        <p className="whitespace-pre-wrap break-words">{chat.question}</p>
                      </div>
                    </div>

                    {/* Assistant Response */}
                    <div className="flex items-start gap-3">
                      <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-white/[0.08] bg-[#141418]">
                        <Bot className="h-3.5 w-3.5 text-indigo-400" />
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className="mb-1 flex items-center gap-2 text-xs text-zinc-500">
                          <span className="font-medium text-zinc-300">AI Mitra</span>
                          {chat.engine && (
                            <span className="rounded border border-white/[0.07] bg-white/[0.03] px-1.5 py-0.5 font-mono text-[10px] text-zinc-400">
                              {formatEngineLabel(chat.engine)}
                            </span>
                          )}
                          <span>{getMessageTime(chat)}</span>
                        </div>
                        <MarkdownText content={chat.answer} />
                        <div className="mt-2 flex items-center gap-1 opacity-70 transition-opacity group-hover:opacity-100">
                          <button
                            type="button"
                            onClick={() => handleCopy(chat.id, chat.answer)}
                            className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] text-zinc-500 transition-colors hover:bg-white/[0.06] hover:text-zinc-200"
                          >
                            {copiedId === chat.id ? (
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
                          <button
                            type="button"
                            onClick={() => deleteSpecificChat(chat.id)}
                            className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] text-zinc-500 transition-colors hover:bg-red-500/10 hover:text-red-400"
                          >
                            <Trash2 className="h-3 w-3" />
                            Delete
                          </button>
                        </div>
                      </div>
                    </div>
                  </article>
                ))}

                {isLoading && (
                  <div className="flex items-start gap-3">
                    <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-white/[0.08] bg-[#141418]">
                      <Loader2 className="h-3.5 w-3.5 animate-spin text-indigo-400" />
                    </div>
                    <div className="pt-1 text-sm text-zinc-400">Thinking with {formatEngineLabel(selectedEngine)}...</div>
                  </div>
                )}
                <div ref={chatEndRef} />
              </div>
            )}
          </div>
        </div>

        {/* Sticky Composer */}
        <div className="shrink-0 border-t border-white/[0.06] bg-[#09090b]/90 px-4 py-3.5 backdrop-blur-md lg:px-6">
          <div className="mx-auto max-w-3xl">
            {error && (
              <div className="mb-2.5 flex items-center justify-between gap-3 rounded-lg border border-red-500/25 bg-red-500/10 px-3 py-2 text-xs text-red-300">
                <span className="truncate">{error}</span>
                <button
                  type="button"
                  onClick={() => setError(null)}
                  className="shrink-0 text-red-200 hover:underline"
                >
                  Dismiss
                </button>
              </div>
            )}

            <div className="rounded-2xl border border-white/[0.1] bg-[#111114] p-2 shadow-lg shadow-black/30 focus-within:border-indigo-500/50">
              <Textarea
                value={currentMessage}
                onChange={(e) => setCurrentMessage(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault()
                    handleSendMessage()
                  }
                }}
                placeholder="Ask a question... (Enter to send, Shift+Enter for new line)"
                rows={1}
                className="max-h-40 min-h-[44px] resize-none border-0 bg-transparent px-2.5 py-2 text-sm text-white shadow-none placeholder:text-zinc-500 focus-visible:ring-0"
              />

              <div className="flex flex-wrap items-center justify-between gap-2 px-1.5 pt-1">
                <div className="flex items-center gap-1.5">
                  <Select value={selectedEngine} onValueChange={setSelectedEngine}>
                    <SelectTrigger className="h-8 w-auto min-w-[175px] max-w-[260px] border-white/[0.08] bg-white/[0.03] px-2.5 font-mono text-[11px] text-zinc-200 hover:bg-white/[0.06] focus:ring-0">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent className="border-white/[0.1] bg-[#141418] text-zinc-100">
                      {engines.map((engine) => (
                        <SelectItem key={engine} value={engine} className="font-mono text-xs">
                          {engine}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>

                  <Popover>
                    <PopoverTrigger asChild>
                      <Button
                        variant="ghost"
                        size="sm"
                        className="h-8 gap-1.5 px-2.5 text-xs text-zinc-400 hover:bg-white/[0.06] hover:text-zinc-200"
                      >
                        <SlidersHorizontal className="h-3.5 w-3.5" />
                        <span className="hidden sm:inline">
                          {useHistory ? `Memory (${maxHistory})` : 'No memory'}
                        </span>
                      </Button>
                    </PopoverTrigger>
                    <PopoverContent align="start" className="w-64 border-white/[0.1] bg-[#141418] p-4 text-zinc-100">
                      <div className="space-y-4">
                        <div className="flex items-center justify-between">
                          <div>
                            <Label htmlFor="use-history-switch" className="text-xs font-medium text-white">
                              Use chat memory
                            </Label>
                            <p className="text-[11px] text-zinc-500">Send prior turns as context</p>
                          </div>
                          <Switch
                            id="use-history-switch"
                            checked={useHistory}
                            onCheckedChange={setUseHistory}
                          />
                        </div>
                        <div className="space-y-1.5">
                          <Label htmlFor="max-history-input" className="text-xs text-zinc-300">
                            Max turns (1–50)
                          </Label>
                          <Input
                            id="max-history-input"
                            type="number"
                            min={1}
                            max={50}
                            disabled={!useHistory}
                            value={maxHistory}
                            onChange={(e) =>
                              setMaxHistory(Math.min(50, Math.max(1, parseInt(e.target.value, 10) || 10)))
                            }
                            className="h-8 border-white/[0.1] bg-[#09090b] text-xs text-white"
                          />
                        </div>
                      </div>
                    </PopoverContent>
                  </Popover>
                </div>

                <Button
                  size="icon"
                  onClick={() => handleSendMessage()}
                  disabled={isLoading || !currentMessage.trim()}
                  aria-label="Send message"
                  className="h-8 w-8 rounded-lg bg-indigo-600 text-white hover:bg-indigo-500 disabled:bg-white/[0.08] disabled:text-zinc-500"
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
        </div>
      </div>
    </AppShell>
  )
}
