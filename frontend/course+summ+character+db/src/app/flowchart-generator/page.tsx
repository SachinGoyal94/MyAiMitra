'use client'

import { useState } from 'react'
import {
  AlertCircle,
  Check,
  Code2,
  Copy,
  Download,
  Eye,
  GitBranch,
  Loader2,
  RotateCcw,
  Sparkles,
} from 'lucide-react'
import { BACKEND_URLS } from '@/config/backend_urls'
import AppShell from '@/components/AppShell'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Textarea } from '@/components/ui/textarea'

const EXAMPLES = [
  'If user age >= 18 they can drive LMV, and if >= 24 they can drive HMV, else not eligible.',
  'User submits login -> validate credentials -> if valid load dashboard, else increment retries and lock after 3 failures.',
  'Customer places order -> check inventory -> if in stock charge payment and ship, else notify out of stock.',
]

export default function FlowchartGenerator() {
  const [input, setInput] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [htmlContent, setHtmlContent] = useState<string | null>(null)
  const [flowchartId, setFlowchartId] = useState<string | null>(null)
  const [generatedCode, setGeneratedCode] = useState<string>('')
  const [definition, setDefinition] = useState<string>('')
  const [copiedKey, setCopiedKey] = useState<'code' | 'dsl' | null>(null)

  const API_BASE_URL = BACKEND_URLS.FLOWCHART

  const handleGenerate = async () => {
    const query = input.trim()
    if (!query || isLoading) return

    setIsLoading(true)
    setError(null)
    setHtmlContent(null)
    setFlowchartId(null)
    setGeneratedCode('')
    setDefinition('')

    try {
      const genRes = await fetch(`${API_BASE_URL}/generate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query }),
      })
      if (!genRes.ok) {
        const errData = await genRes.json().catch(() => ({}))
        throw new Error(errData.detail || `API Error (${genRes.status})`)
      }
      const data = await genRes.json()
      if (!data.success) throw new Error(data.message || 'Failed to generate flowchart.')

      setFlowchartId(String(data.flowchart_id ?? ''))
      setGeneratedCode(String(data.generated_code ?? ''))
      setDefinition(String(data.flowchart_definition ?? ''))

      if (data.download_url) {
        const htmlRes = await fetch(`${API_BASE_URL}${data.download_url}`)
        if (!htmlRes.ok) throw new Error('Generated diagram could not be downloaded for preview.')
        setHtmlContent(await htmlRes.text())
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to generate flowchart.')
    } finally {
      setIsLoading(false)
    }
  }

  const handleDownload = () => {
    if (!htmlContent || !flowchartId) return
    const blob = new Blob([htmlContent], { type: 'text/html' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `flowchart_${flowchartId}.html`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  }

  const handleCopy = async (key: 'code' | 'dsl', text: string) => {
    try {
      await navigator.clipboard.writeText(text)
      setCopiedKey(key)
      setTimeout(() => setCopiedKey((curr) => (curr === key ? null : curr)), 1800)
    } catch {
      // ignore
    }
  }

  return (
    <AppShell
      title="Flowchart Maker"
      subtitle="Convert plain-English logic into interactive HTML diagrams"
      badge={
        flowchartId ? (
          <Badge className="border-emerald-500/25 bg-emerald-500/10 font-mono text-[10px] text-emerald-300 hover:bg-emerald-500/10">
            {flowchartId}
          </Badge>
        ) : (
          <Badge className="border-rose-500/25 bg-rose-500/10 text-[11px] text-rose-300 hover:bg-rose-500/10">
            Live Preview
          </Badge>
        )
      }
      actions={
        htmlContent ? (
          <Button
            variant="outline"
            size="sm"
            onClick={handleDownload}
            className="h-8 gap-1.5 border-white/[0.1] bg-white/[0.03] text-xs text-zinc-200 hover:bg-white/[0.07]"
          >
            <Download className="h-3.5 w-3.5" />
            Download HTML
          </Button>
        ) : null
      }
    >
      <div className="mx-auto grid max-w-6xl grid-cols-1 gap-6 px-4 py-6 md:grid-cols-[320px_1fr] xl:grid-cols-[380px_1fr] lg:px-8 lg:py-8">
        {/* Prompt Panel */}
        <section className="h-fit space-y-5 rounded-2xl border border-white/[0.08] bg-[#111114] p-5">
          <div className="space-y-2">
            <Label htmlFor="fc-input" className="text-xs font-medium text-zinc-300">
              Describe your process or logic
            </Label>
            <Textarea
              id="fc-input"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              rows={7}
              placeholder="e.g., User logs in -> validate credentials -> if valid show dashboard, else show error..."
              className="resize-none border-white/[0.1] bg-[#09090b] text-sm leading-relaxed text-white placeholder:text-zinc-600 focus-visible:border-indigo-500"
            />
          </div>

          <div className="space-y-2">
            <p className="text-xs font-medium text-zinc-400">Quick examples</p>
            <div className="space-y-1.5">
              {EXAMPLES.map((example, idx) => (
                <button
                  key={idx}
                  type="button"
                  onClick={() => {
                    setInput(example)
                    setError(null)
                  }}
                  className="block w-full rounded-lg border border-white/[0.07] bg-white/[0.02] px-3 py-2 text-left text-xs leading-relaxed text-zinc-400 transition-colors hover:border-white/[0.14] hover:bg-white/[0.04] hover:text-zinc-200"
                >
                  {example}
                </button>
              ))}
            </div>
          </div>

          <div className="flex gap-2">
            <Button
              onClick={handleGenerate}
              disabled={isLoading || !input.trim()}
              className="h-10 flex-1 bg-indigo-600 text-white hover:bg-indigo-500"
            >
              {isLoading ? (
                <>
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                  Generating...
                </>
              ) : (
                <>
                  <Sparkles className="mr-2 h-4 w-4" />
                  Generate Diagram
                </>
              )}
            </Button>
            {(input || htmlContent) && (
              <Button
                variant="outline"
                size="icon"
                onClick={() => {
                  setInput('')
                  setHtmlContent(null)
                  setFlowchartId(null)
                  setGeneratedCode('')
                  setDefinition('')
                  setError(null)
                }}
                aria-label="Reset"
                className="h-10 w-10 shrink-0 border-white/[0.1] bg-white/[0.02] text-zinc-300 hover:bg-white/[0.06]"
              >
                <RotateCcw className="h-4 w-4" />
              </Button>
            )}
          </div>

          {error && (
            <div className="flex items-start gap-2 rounded-xl border border-red-500/25 bg-red-500/10 p-3 text-xs text-red-300">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}
        </section>

        {/* Preview / Code / DSL */}
        <section className="flex min-h-[500px] flex-col rounded-2xl border border-white/[0.08] bg-[#111114] p-5">
          {htmlContent ? (
            <Tabs defaultValue="preview" className="flex flex-1 flex-col">
              <TabsList className="mb-4 grid w-full grid-cols-3 border border-white/[0.08] bg-[#09090b] p-1 sm:w-auto sm:inline-grid">
                <TabsTrigger value="preview" className="gap-1.5 text-xs data-[state=active]:bg-white/[0.1] data-[state=active]:text-white">
                  <Eye className="h-3.5 w-3.5" />
                  Preview
                </TabsTrigger>
                <TabsTrigger value="code" className="gap-1.5 text-xs data-[state=active]:bg-white/[0.1] data-[state=active]:text-white">
                  <Code2 className="h-3.5 w-3.5" />
                  Python
                </TabsTrigger>
                <TabsTrigger value="dsl" className="gap-1.5 text-xs data-[state=active]:bg-white/[0.1] data-[state=active]:text-white">
                  <GitBranch className="h-3.5 w-3.5" />
                  DSL
                </TabsTrigger>
              </TabsList>

              <TabsContent value="preview" className="mt-0 flex-1">
                {/* Opaque-origin sandboxed preview: renders diagram JS without access to app cookies/storage. */}
                <iframe
                  title="Generated Flowchart Preview"
                  srcDoc={htmlContent}
                  sandbox="allow-scripts"
                  className="h-[480px] w-full rounded-xl border border-white/[0.08] bg-white"
                />
              </TabsContent>

              <TabsContent value="code" className="mt-0 flex-1">
                <div className="overflow-hidden rounded-xl border border-white/[0.08] bg-[#09090b]">
                  <div className="flex items-center justify-between border-b border-white/[0.06] px-3 py-2">
                    <span className="font-mono text-[11px] text-zinc-500">python</span>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => handleCopy('code', generatedCode)}
                      className="h-7 gap-1 text-xs text-zinc-400 hover:text-white"
                    >
                      {copiedKey === 'code' ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
                      {copiedKey === 'code' ? 'Copied' : 'Copy'}
                    </Button>
                  </div>
                  <pre className="max-h-[440px] overflow-auto p-4 font-mono text-xs leading-relaxed text-zinc-200">
                    <code>{generatedCode}</code>
                  </pre>
                </div>
              </TabsContent>

              <TabsContent value="dsl" className="mt-0 flex-1">
                <div className="overflow-hidden rounded-xl border border-white/[0.08] bg-[#09090b]">
                  <div className="flex items-center justify-between border-b border-white/[0.06] px-3 py-2">
                    <span className="font-mono text-[11px] text-zinc-500">flowchart.js DSL</span>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => handleCopy('dsl', definition)}
                      className="h-7 gap-1 text-xs text-zinc-400 hover:text-white"
                    >
                      {copiedKey === 'dsl' ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
                      {copiedKey === 'dsl' ? 'Copied' : 'Copy'}
                    </Button>
                  </div>
                  <pre className="max-h-[440px] overflow-auto p-4 font-mono text-xs leading-relaxed text-zinc-200">
                    <code>{definition}</code>
                  </pre>
                </div>
              </TabsContent>
            </Tabs>
          ) : (
            <div className="flex flex-1 flex-col items-center justify-center p-8 text-center">
              <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl border border-rose-500/20 bg-rose-500/10">
                <GitBranch className="h-5 w-5 text-rose-400" />
              </div>
              <h2 className="text-base font-semibold text-white">Live diagram canvas</h2>
              <p className="mt-1.5 max-w-sm text-sm text-zinc-400">
                Describe conditions, loops, or workflows on the left. Your diagram previews right here along with its generated Python and flowchart DSL.
              </p>
            </div>
          )}
        </section>
      </div>
    </AppShell>
  )
}
