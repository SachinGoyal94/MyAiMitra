'use client'

import { useState, useEffect, useRef } from 'react'
import {
  AlertCircle,
  ArrowUp,
  CheckCircle2,
  Database,
  Eye,
  EyeOff,
  Loader2,
  Plug,
  ShieldCheck,
  Trash2,
} from 'lucide-react'
import AppShell from '@/components/AppShell'
import MarkdownText from '@/components/MarkdownText'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'

interface ChatMessage {
  id: number
  type: 'user' | 'assistant'
  content: string
  timestamp: string
}

interface DatabaseConfig {
  mysql_host: string
  mysql_user: string
  mysql_password: string
  mysql_db: string
  mysql_port: string
}

const EXAMPLE_QUERIES = [
  'Show me all tables',
  'How many users do we have?',
  'What are our top-selling products?',
  'Find recent orders',
]

export default function DBChatPage() {
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [currentQuery, setCurrentQuery] = useState('')
  const [mockMode, setMockMode] = useState(true)
  const [showPassword, setShowPassword] = useState(false)
  const chatEndRef = useRef<HTMLDivElement>(null)

  const [dbConfig, setDbConfig] = useState<DatabaseConfig>({
    mysql_host: '',
    mysql_user: '',
    mysql_password: '',
    mysql_db: '',
    mysql_port: '3306',
  })

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, isLoading])

  const configComplete = Boolean(
    dbConfig.mysql_host.trim() &&
      dbConfig.mysql_user.trim() &&
      dbConfig.mysql_password &&
      dbConfig.mysql_db.trim() &&
      dbConfig.mysql_port.trim()
  )

  const handleConfigChange = (field: keyof DatabaseConfig, value: string) => {
    setDbConfig((prev) => ({ ...prev, [field]: value }))
  }

  const handleSendMessage = async (promptOverride?: string) => {
    const query = (promptOverride ?? currentQuery).trim()
    if (!query || isLoading) return

    if (!mockMode && !configComplete) {
      setError('Fill in all MySQL connection fields before sending a query.')
      return
    }

    setMessages((prev) => [
      ...prev,
      { id: Date.now(), type: 'user', content: query, timestamp: new Date().toISOString() },
    ])
    setCurrentQuery('')
    setIsLoading(true)
    setError(null)
    setNotice(null)

    try {
      let answer = ''
      if (mockMode) {
        await new Promise((resolve) => setTimeout(resolve, 650))
        const q = query.toLowerCase()
        if (q.includes('table') || q.includes('show')) {
          answer =
            '### Tables Found (Demo)\n- `users` — accounts and profiles\n- `orders` — customer orders\n- `products` — catalog and inventory\n- `categories` — product groups\n- `order_items` — order line items'
        } else if (q.includes('user') || q.includes('customer')) {
          answer =
            '### User Summary (Demo)\n- **Total users:** 1,247\n- **Active (30d):** 892 (71.5%)\n- **New signups (30d):** 45'
        } else if (q.includes('order') || q.includes('purchase')) {
          answer =
            '### Order Summary (Demo)\n- **Total orders:** 3,456\n- **Revenue:** $124,567.89\n- **Average order value:** $36.04\n- **Last 24h:** 23 orders'
        } else if (q.includes('product') || q.includes('inventory')) {
          answer =
            '### Inventory Snapshot (Demo)\n1. **Premium Widget** — 234 sold, 45 in stock\n2. **Standard Gadget** — 189 sold, 67 in stock\n3. **Deluxe Tool** — 156 sold, 12 in stock'
        } else {
          answer = `Demo response for: **${query}**\n\nSwitch to **Live DB** in the left panel to query your own public MySQL or TiDB database over a read-only session.`
        }
      } else {
        const res = await fetch('/api/database-chat', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ query, ...dbConfig }),
        })
        if (!res.ok) {
          const errData = await res.json().catch(() => ({}))
          throw new Error(errData.error || `Query failed (${res.status}).`)
        }
        const data = await res.json()
        answer = String(data.response || data.answer || 'No response received.')
      }

      setMessages((prev) => [
        ...prev,
        { id: Date.now() + 1, type: 'assistant', content: answer, timestamp: new Date().toISOString() },
      ])
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to run query.')
    } finally {
      setIsLoading(false)
    }
  }

  const testConnection = async () => {
    if (mockMode) {
      setNotice('Demo Mode works offline — switch to Live DB to test a real MySQL connection.')
      setError(null)
      return
    }
    if (!configComplete) {
      setError('Fill in all database connection fields first.')
      setNotice(null)
      return
    }
    setIsLoading(true)
    setError(null)
    setNotice(null)
    try {
      const res = await fetch('/api/database-chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query: 'SELECT 1 as test', ...dbConfig }),
      })
      if (!res.ok) {
        const errData = await res.json().catch(() => ({}))
        throw new Error(errData.error || `Connection test failed (${res.status}).`)
      }
      setNotice(`Connected cleanly to ${dbConfig.mysql_db} on ${dbConfig.mysql_host}.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Connection test failed.')
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <AppShell
      title="Database Chat"
      subtitle="Ask natural-language questions against a MySQL database"
      fullHeight
      badge={
        mockMode ? (
          <Badge className="border-amber-500/25 bg-amber-500/10 text-[11px] text-amber-300 hover:bg-amber-500/10">
            Demo
          </Badge>
        ) : (
          <Badge className="gap-1 border-emerald-500/25 bg-emerald-500/10 text-[11px] text-emerald-300 hover:bg-emerald-500/10">
            <ShieldCheck className="h-3 w-3" />
            Read-only
          </Badge>
        )
      }
      actions={
        messages.length > 0 ? (
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              setMessages([])
              setError(null)
              setNotice(null)
            }}
            className="h-8 gap-1.5 border-white/[0.1] bg-white/[0.03] text-xs text-zinc-300 hover:bg-white/[0.07]"
          >
            <Trash2 className="h-3.5 w-3.5" />
            Clear
          </Button>
        ) : null
      }
    >
      <div className="flex h-full flex-col overflow-y-auto lg:flex-row lg:overflow-hidden">
        {/* Connection Sidebar */}
        <aside className="shrink-0 border-b border-white/[0.07] bg-[#0c0c0f] p-4 lg:w-80 lg:overflow-y-auto lg:border-b-0 lg:border-r">
          <div className="space-y-4">
            {/* Mode toggle */}
            <div className="grid grid-cols-2 rounded-lg border border-white/[0.07] bg-[#09090b] p-1">
              <button
                type="button"
                onClick={() => {
                  setMockMode(true)
                  setError(null)
                  setNotice(null)
                }}
                className={`rounded-md py-1.5 text-xs font-medium transition-colors ${
                  mockMode ? 'bg-white/[0.1] text-white' : 'text-zinc-400 hover:text-zinc-200'
                }`}
              >
                Demo Mode
              </button>
              <button
                type="button"
                onClick={() => {
                  setMockMode(false)
                  setError(null)
                  setNotice(null)
                }}
                className={`rounded-md py-1.5 text-xs font-medium transition-colors ${
                  !mockMode ? 'bg-white/[0.1] text-white' : 'text-zinc-400 hover:text-zinc-200'
                }`}
              >
                Live DB
              </button>
            </div>

            {mockMode ? (
              <div className="space-y-3 rounded-xl border border-white/[0.07] bg-white/[0.02] p-3.5 text-xs leading-relaxed text-zinc-400">
                <p className="font-medium text-zinc-200">Offline demo database</p>
                <p>
                  Try queries against a simulated e-commerce schema (
                  <code className="rounded bg-white/[0.06] px-1 py-0.5 font-mono text-[11px] text-zinc-200">users</code>,{' '}
                  <code className="rounded bg-white/[0.06] px-1 py-0.5 font-mono text-[11px] text-zinc-200">orders</code>,{' '}
                  <code className="rounded bg-white/[0.06] px-1 py-0.5 font-mono text-[11px] text-zinc-200">products</code>,{' '}
                  <code className="rounded bg-white/[0.06] px-1 py-0.5 font-mono text-[11px] text-zinc-200">categories</code>
                  ). Switch to <strong className="text-zinc-200">Live DB</strong> to connect a
                  public MySQL or TiDB instance.
                </p>
              </div>
            ) : (
              <div className="space-y-3">
                <div className="flex items-start gap-2 rounded-xl border border-emerald-500/20 bg-emerald-500/5 p-3 text-[11px] leading-relaxed text-emerald-200/90">
                  <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-400" />
                  <span>
                    Every session is forced <strong>read-only</strong> and private/internal IPs are
                    blocked.
                  </span>
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="mysql_host" className="text-xs text-zinc-300">
                    Host
                  </Label>
                  <Input
                    id="mysql_host"
                    value={dbConfig.mysql_host}
                    onChange={(e) => handleConfigChange('mysql_host', e.target.value)}
                    placeholder="gateway01.us-east-1.prod.aws.tidbcloud.com"
                    className="h-9 border-white/[0.1] bg-[#09090b] text-xs text-white placeholder:text-zinc-600"
                  />
                </div>

                <div className="grid grid-cols-[1fr_84px] gap-2">
                  <div className="space-y-1.5">
                    <Label htmlFor="mysql_db" className="text-xs text-zinc-300">
                      Database
                    </Label>
                    <Input
                      id="mysql_db"
                      value={dbConfig.mysql_db}
                      onChange={(e) => handleConfigChange('mysql_db', e.target.value)}
                      placeholder="test"
                      className="h-9 border-white/[0.1] bg-[#09090b] text-xs text-white placeholder:text-zinc-600"
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="mysql_port" className="text-xs text-zinc-300">
                      Port
                    </Label>
                    <Input
                      id="mysql_port"
                      value={dbConfig.mysql_port}
                      onChange={(e) => handleConfigChange('mysql_port', e.target.value)}
                      placeholder="3306"
                      className="h-9 border-white/[0.1] bg-[#09090b] font-mono text-xs text-white placeholder:text-zinc-600"
                    />
                  </div>
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="mysql_user" className="text-xs text-zinc-300">
                    Username
                  </Label>
                  <Input
                    id="mysql_user"
                    value={dbConfig.mysql_user}
                    onChange={(e) => handleConfigChange('mysql_user', e.target.value)}
                    placeholder="readonly_user"
                    className="h-9 border-white/[0.1] bg-[#09090b] text-xs text-white placeholder:text-zinc-600"
                  />
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="mysql_password" className="text-xs text-zinc-300">
                    Password
                  </Label>
                  <div className="relative">
                    <Input
                      id="mysql_password"
                      type={showPassword ? 'text' : 'password'}
                      value={dbConfig.mysql_password}
                      onChange={(e) => handleConfigChange('mysql_password', e.target.value)}
                      placeholder="••••••••"
                      className="h-9 border-white/[0.1] bg-[#09090b] pr-9 text-xs text-white placeholder:text-zinc-600"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((s) => !s)}
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                      className="absolute right-2.5 top-1/2 -translate-y-1/2 text-zinc-500 hover:text-zinc-300"
                    >
                      {showPassword ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
                    </button>
                  </div>
                </div>

                <Button
                  variant="outline"
                  onClick={testConnection}
                  disabled={isLoading || !configComplete}
                  className="h-9 w-full border-emerald-500/30 bg-emerald-500/10 text-xs text-emerald-300 hover:bg-emerald-500/20"
                >
                  <Plug className="mr-1.5 h-3.5 w-3.5" />
                  Test Connection
                </Button>
              </div>
            )}

            {notice && (
              <div className="flex items-start gap-2 rounded-xl border border-emerald-500/25 bg-emerald-500/10 p-3 text-xs text-emerald-300">
                <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <span>{notice}</span>
              </div>
            )}

            {error && (
              <div className="flex items-start gap-2 rounded-xl border border-red-500/25 bg-red-500/10 p-3 text-xs text-red-300">
                <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <span>{error}</span>
              </div>
            )}
          </div>
        </aside>

        {/* Chat Stream */}
        <div className="flex min-h-[420px] flex-1 flex-col lg:min-h-0">
          <div className="flex-1 overflow-y-auto px-4 py-6 lg:px-6">
            <div className="mx-auto flex min-h-full max-w-3xl flex-col">
              {messages.length === 0 ? (
                <div className="my-auto py-10 text-center">
                  <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-2xl border border-emerald-500/20 bg-emerald-500/10">
                    <Database className="h-5 w-5 text-emerald-400" />
                  </div>
                  <h2 className="text-lg font-semibold text-white">Query your database in plain English</h2>
                  <p className="mx-auto mt-1.5 max-w-md text-sm text-zinc-400">
                    {mockMode
                      ? 'Pick an example query below to explore the simulated schema.'
                      : 'Enter your MySQL credentials on the left and ask about tables, counts, or summaries.'}
                  </p>
                  <div className="mx-auto mt-6 grid max-w-lg grid-cols-1 gap-2 sm:grid-cols-2">
                    {EXAMPLE_QUERIES.map((q) => (
                      <button
                        key={q}
                        type="button"
                        onClick={() => handleSendMessage(q)}
                        className="rounded-xl border border-white/[0.08] bg-white/[0.025] px-3.5 py-2.5 text-left text-xs text-zinc-300 transition-colors hover:border-emerald-500/35 hover:bg-white/[0.05] hover:text-white"
                      >
                        {q}
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="space-y-6 pb-4">
                  {messages.map((msg) =>
                    msg.type === 'user' ? (
                      <div key={msg.id} className="flex justify-end">
                        <div className="max-w-[85%] rounded-2xl rounded-tr-sm border border-emerald-500/25 bg-emerald-600/20 px-4 py-2.5 text-sm text-zinc-100">
                          <p className="whitespace-pre-wrap break-words">{msg.content}</p>
                        </div>
                      </div>
                    ) : (
                      <div key={msg.id} className="flex items-start gap-3">
                        <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-emerald-500/20 bg-emerald-500/10">
                          <Database className="h-3.5 w-3.5 text-emerald-400" />
                        </div>
                        <div className="min-w-0 flex-1">
                          <MarkdownText content={msg.content} />
                          <p className="mt-1 text-[10px] text-zinc-600">
                            {new Date(msg.timestamp).toLocaleTimeString([], {
                              hour: '2-digit',
                              minute: '2-digit',
                            })}
                          </p>
                        </div>
                      </div>
                    )
                  )}
                  {isLoading && (
                    <div className="flex items-center gap-2 text-xs text-zinc-400">
                      <Loader2 className="h-3.5 w-3.5 animate-spin text-emerald-400" />
                      Running read-only query...
                    </div>
                  )}
                  <div ref={chatEndRef} />
                </div>
              )}
            </div>
          </div>

          <div className="shrink-0 border-t border-white/[0.06] bg-[#09090b]/90 px-4 py-3.5 lg:px-6">
            <div className="mx-auto max-w-3xl">
              <div className="flex items-end gap-2 rounded-2xl border border-white/[0.1] bg-[#111114] p-2 focus-within:border-emerald-500/50">
                <Textarea
                  value={currentQuery}
                  onChange={(e) => setCurrentQuery(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !e.shiftKey) {
                      e.preventDefault()
                      handleSendMessage()
                    }
                  }}
                  rows={1}
                  placeholder="Ask about your tables, row counts, or trends..."
                  className="max-h-36 min-h-[40px] flex-1 resize-none border-0 bg-transparent px-2.5 py-2 text-sm text-white shadow-none placeholder:text-zinc-500 focus-visible:ring-0"
                />
                <Button
                  size="icon"
                  onClick={() => handleSendMessage()}
                  disabled={isLoading || !currentQuery.trim()}
                  className="h-8 w-8 shrink-0 rounded-lg bg-emerald-600 text-white hover:bg-emerald-500 disabled:bg-white/[0.08] disabled:text-zinc-500"
                >
                  {isLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : <ArrowUp className="h-4 w-4" />}
                </Button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </AppShell>
  )
}
