'use client'

import { useEffect, useState } from 'react'
import {
  AlertCircle,
  BookOpen,
  Check,
  Clock,
  Copy,
  Download,
  FileText,
  Globe,
  Link2,
  Loader2,
  PenTool,
  Share2,
  Sparkles,
  Youtube,
} from 'lucide-react'
import { BACKEND_URLS } from '@/config/backend_urls'
import AppShell from '@/components/AppShell'
import MarkdownText from '@/components/MarkdownText'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'

interface OutputResult {
  kind: 'summary' | 'blog'
  source: 'web' | 'youtube'
  text: string
  url: string
  language: string
  processingTimeMs: number
}

const LANGUAGE_PRESETS = ['en', 'hi', 'es', 'fr', 'de', 'ja', 'zh']
const API_TIMEOUT_MS = 60_000

export default function Summarizer() {
  const [source, setSource] = useState<'web' | 'youtube'>('web')
  const [mode, setMode] = useState<'summary' | 'blog'>('summary')
  const [urlInput, setUrlInput] = useState('')
  const [language, setLanguage] = useState('en')
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [summaryCache, setSummaryCache] = useState<OutputResult | null>(null)
  const [output, setOutput] = useState<OutputResult | null>(null)
  const [copied, setCopied] = useState(false)
  const [canShare, setCanShare] = useState(false)

  useEffect(() => {
    setCanShare(typeof navigator !== 'undefined' && typeof navigator.share === 'function')
  }, [])

  const API_BASE = BACKEND_URLS.SUMMARIZER

  const validateUrl = (raw: string, expectedSource: 'web' | 'youtube'): string | null => {
    const trimmed = raw.trim()
    if (!trimmed) return 'Please enter a URL.'
    try {
      const parsed = new URL(trimmed)
      if (!['http:', 'https:'].includes(parsed.protocol)) {
        return 'URL must start with https:// or http://'
      }
      if (
        expectedSource === 'youtube' &&
        !parsed.hostname.includes('youtube.com') &&
        !parsed.hostname.includes('youtu.be')
      ) {
        return 'Please enter a valid YouTube link (youtube.com or youtu.be).'
      }
      return null
    } catch {
      return expectedSource === 'youtube'
        ? 'Enter a valid YouTube URL (e.g., https://youtu.be/...)'
        : 'Enter a valid website URL (e.g., https://example.com/article)'
    }
  }

  const runRequest = async (targetMode: 'summary' | 'blog', useExistingSummary = false) => {
    const targetUrl = urlInput.trim()
    const urlError = validateUrl(targetUrl, source)
    if (urlError) {
      setError(urlError)
      return
    }
    const lang = language.trim().toLowerCase() || 'en'

    setIsLoading(true)
    setError(null)
    const start = Date.now()

    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), API_TIMEOUT_MS)

    try {
      const params = new URLSearchParams({ url: targetUrl, lang })
      if (targetMode === 'blog' && useExistingSummary && summaryCache?.url === targetUrl) {
        params.set('summary', summaryCache.text)
      }
      const path =
        targetMode === 'summary'
          ? source === 'youtube'
            ? '/summarize/youtube'
            : '/summarize/web'
          : source === 'youtube'
            ? '/generate-blog/youtube'
            : '/generate-blog/web'

      const response = await fetch(`${API_BASE}${path}?${params.toString()}`, {
        method: 'GET',
        signal: controller.signal,
        headers: { Accept: 'application/json' },
      })
      if (!response.ok) {
        const errData = await response.json().catch(() => ({}))
        throw new Error(
          (typeof errData.detail === 'string' && errData.detail) ||
            `HTTP ${response.status}: ${response.statusText}`
        )
      }
      const data = await response.json()
      const text = String(
        targetMode === 'summary'
          ? data.summary ?? ''
          : data.response ?? data.blog ?? data.content ?? ''
      ).trim()
      if (!text) throw new Error('The service returned an empty result.')

      const next: OutputResult = {
        kind: targetMode,
        source,
        text,
        url: targetUrl,
        language: lang,
        processingTimeMs: Date.now() - start,
      }
      setOutput(next)
      if (targetMode === 'summary') setSummaryCache(next)
      setMode(targetMode)
    } catch (err) {
      if (err instanceof Error && err.name === 'AbortError') {
        setError('Request timed out after 60 seconds. The server may be waking up — please retry.')
      } else {
        setError(err instanceof Error ? err.message : 'Processing failed.')
      }
    } finally {
      clearTimeout(timer)
      setIsLoading(false)
    }
  }

  const handleCopy = async () => {
    if (!output) return
    try {
      await navigator.clipboard.writeText(output.text)
      setCopied(true)
      setTimeout(() => setCopied(false), 1800)
    } catch {
      // ignore
    }
  }

  const handleDownload = () => {
    if (!output) return
    const blob = new Blob([output.text], { type: 'text/markdown' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${output.kind}-${output.source}-${Date.now()}.md`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  }

  const wordCount = output ? output.text.split(/\s+/).filter(Boolean).length : 0

  return (
    <AppShell
      title="Summarizer"
      subtitle="Distill websites and YouTube videos into summaries or blog posts"
      badge={
        <Badge className="border-amber-500/25 bg-amber-500/10 text-[11px] text-amber-300 hover:bg-amber-500/10">
          Web & YouTube
        </Badge>
      }
    >
      <div className="mx-auto grid max-w-6xl grid-cols-1 gap-6 px-4 py-6 md:grid-cols-[310px_1fr] xl:grid-cols-[360px_1fr] lg:px-8 lg:py-8">
        {/* Controls Panel */}
        <section className="h-fit space-y-5 rounded-2xl border border-white/[0.08] bg-[#111114] p-5">
          {/* Source Switch */}
          <div className="space-y-1.5">
            <Label className="text-xs font-medium text-zinc-300">Source</Label>
            <div className="grid grid-cols-2 rounded-lg border border-white/[0.07] bg-[#09090b] p-1">
              <button
                type="button"
                onClick={() => {
                  setSource('web')
                  setError(null)
                }}
                className={`flex items-center justify-center gap-1.5 rounded-md py-2 text-xs font-medium transition-colors ${
                  source === 'web' ? 'bg-white/[0.1] text-white' : 'text-zinc-400 hover:text-zinc-200'
                }`}
              >
                <Globe className="h-3.5 w-3.5" />
                Website
              </button>
              <button
                type="button"
                onClick={() => {
                  setSource('youtube')
                  setError(null)
                }}
                className={`flex items-center justify-center gap-1.5 rounded-md py-2 text-xs font-medium transition-colors ${
                  source === 'youtube' ? 'bg-white/[0.1] text-white' : 'text-zinc-400 hover:text-zinc-200'
                }`}
              >
                <Youtube className="h-3.5 w-3.5" />
                YouTube
              </button>
            </div>
          </div>

          {/* Output Mode */}
          <div className="space-y-1.5">
            <Label className="text-xs font-medium text-zinc-300">Output Format</Label>
            <div className="grid grid-cols-2 rounded-lg border border-white/[0.07] bg-[#09090b] p-1">
              <button
                type="button"
                onClick={() => setMode('summary')}
                className={`flex items-center justify-center gap-1.5 rounded-md py-2 text-xs font-medium transition-colors ${
                  mode === 'summary' ? 'bg-white/[0.1] text-white' : 'text-zinc-400 hover:text-zinc-200'
                }`}
              >
                <FileText className="h-3.5 w-3.5" />
                Summary
              </button>
              <button
                type="button"
                onClick={() => setMode('blog')}
                className={`flex items-center justify-center gap-1.5 rounded-md py-2 text-xs font-medium transition-colors ${
                  mode === 'blog' ? 'bg-white/[0.1] text-white' : 'text-zinc-400 hover:text-zinc-200'
                }`}
              >
                <PenTool className="h-3.5 w-3.5" />
                Blog Post
              </button>
            </div>
          </div>

          {/* URL */}
          <div className="space-y-1.5">
            <Label htmlFor="summ-url" className="text-xs font-medium text-zinc-300">
              {source === 'youtube' ? 'YouTube URL' : 'Website URL'}
            </Label>
            <Input
              id="summ-url"
              type="url"
              value={urlInput}
              onChange={(e) => setUrlInput(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && runRequest(mode)}
              placeholder={
                source === 'youtube'
                  ? 'https://www.youtube.com/watch?v=...'
                  : 'https://example.com/article'
              }
              className="h-10 border-white/[0.1] bg-[#09090b] text-sm text-white placeholder:text-zinc-600 focus-visible:border-indigo-500"
            />
            {source === 'youtube' && (
              <p className="text-[11px] text-zinc-500">
                The video needs captions/transcripts available in the selected language.
              </p>
            )}
          </div>

          {/* Language */}
          <div className="space-y-2">
            <Label htmlFor="summ-lang" className="text-xs font-medium text-zinc-300">
              Output Language Code
            </Label>
            <Input
              id="summ-lang"
              value={language}
              onChange={(e) => setLanguage(e.target.value.toLowerCase())}
              maxLength={10}
              placeholder="en"
              className="h-9 border-white/[0.1] bg-[#09090b] font-mono text-xs text-white placeholder:text-zinc-600"
            />
            <div className="flex flex-wrap gap-1.5">
              {LANGUAGE_PRESETS.map((code) => (
                <button
                  key={code}
                  type="button"
                  onClick={() => setLanguage(code)}
                  className={`rounded-md border px-2 py-0.5 font-mono text-[11px] transition-colors ${
                    language === code
                      ? 'border-amber-500/40 bg-amber-500/15 text-amber-200'
                      : 'border-white/[0.08] bg-white/[0.02] text-zinc-400 hover:text-zinc-200'
                  }`}
                >
                  {code}
                </button>
              ))}
            </div>
          </div>

          <Button
            onClick={() => runRequest(mode)}
            disabled={isLoading || !urlInput.trim()}
            className="h-10 w-full bg-indigo-600 text-white hover:bg-indigo-500"
          >
            {isLoading ? (
              <>
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                {mode === 'summary' ? 'Summarizing...' : 'Writing blog...'}
              </>
            ) : mode === 'summary' ? (
              <>
                <Sparkles className="mr-2 h-4 w-4" />
                Generate Summary
              </>
            ) : (
              <>
                <PenTool className="mr-2 h-4 w-4" />
                Generate Blog Post
              </>
            )}
          </Button>

          {error && (
            <div className="flex items-start gap-2 rounded-xl border border-red-500/25 bg-red-500/10 p-3 text-xs text-red-300">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}
        </section>

        {/* Output Reader */}
        <section className="flex min-h-[460px] flex-col rounded-2xl border border-white/[0.08] bg-[#111114]">
          {output ? (
            <>
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.07] px-5 py-3.5">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <h2 className="text-sm font-semibold text-white">
                      {output.kind === 'summary' ? 'Summary' : 'Blog Post'}
                    </h2>
                    <Badge className="border-white/[0.1] bg-white/[0.05] text-[10px] uppercase text-zinc-300 hover:bg-white/[0.05]">
                      {output.source} • {output.language}
                    </Badge>
                  </div>
                  <div className="mt-1 flex flex-wrap items-center gap-3 text-[11px] text-zinc-500">
                    <span className="inline-flex items-center gap-1">
                      <Clock className="h-3 w-3" />
                      {(output.processingTimeMs / 1000).toFixed(1)}s
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <BookOpen className="h-3 w-3" />
                      {wordCount.toLocaleString()} words
                    </span>
                    <span className="inline-flex max-w-[240px] items-center gap-1 truncate">
                      <Link2 className="h-3 w-3 shrink-0" />
                      {output.url}
                    </span>
                  </div>
                </div>

                <div className="flex items-center gap-1.5">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={handleCopy}
                    className="h-8 gap-1.5 border-white/[0.1] bg-white/[0.03] text-xs text-zinc-200 hover:bg-white/[0.07]"
                  >
                    {copied ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
                    {copied ? 'Copied' : 'Copy'}
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={handleDownload}
                    className="h-8 gap-1.5 border-white/[0.1] bg-white/[0.03] text-xs text-zinc-200 hover:bg-white/[0.07]"
                  >
                    <Download className="h-3.5 w-3.5" />
                    .md
                  </Button>
                  {canShare && (
                    <Button
                      variant="outline"
                      size="icon"
                      onClick={() =>
                        navigator.share?.({ title: output.kind, text: output.text, url: output.url })
                      }
                      aria-label="Share"
                      className="h-8 w-8 border-white/[0.1] bg-white/[0.03] text-zinc-200 hover:bg-white/[0.07]"
                    >
                      <Share2 className="h-3.5 w-3.5" />
                    </Button>
                  )}
                </div>
              </div>

              <div className="flex-1 overflow-y-auto px-6 py-5">
                <MarkdownText content={output.text} />
              </div>

              {output.kind === 'summary' && (
                <div className="flex flex-wrap items-center justify-between gap-3 border-t border-white/[0.07] bg-white/[0.015] px-5 py-3">
                  <p className="text-xs text-zinc-400">
                    Want a long-form article? Expand this summary into a full blog post.
                  </p>
                  <Button
                    size="sm"
                    onClick={() => runRequest('blog', true)}
                    disabled={isLoading}
                    className="h-8 bg-indigo-600 text-xs text-white hover:bg-indigo-500"
                  >
                    <PenTool className="mr-1.5 h-3.5 w-3.5" />
                    Turn into Blog
                  </Button>
                </div>
              )}
            </>
          ) : (
            <div className="flex flex-1 flex-col items-center justify-center p-10 text-center">
              <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl border border-amber-500/20 bg-amber-500/10">
                <FileText className="h-5 w-5 text-amber-400" />
              </div>
              <h2 className="text-base font-semibold text-white">Paste any link to get started</h2>
              <p className="mt-1.5 max-w-sm text-sm text-zinc-400">
                Generate concise summaries or full blog posts directly from web articles and YouTube transcripts in any language.
              </p>
              <div className="mt-6 grid max-w-md grid-cols-1 gap-2 text-left text-xs text-zinc-500 sm:grid-cols-2">
                <div className="rounded-lg border border-white/[0.06] bg-white/[0.02] p-3">
                  <strong className="text-zinc-300">Direct blog mode</strong>
                  <p className="mt-0.5">No need to summarize first — pick Blog Post and run.</p>
                </div>
                <div className="rounded-lg border border-white/[0.06] bg-white/[0.02] p-3">
                  <strong className="text-zinc-300">Language codes</strong>
                  <p className="mt-0.5">Use ISO codes like en, hi, es, fr, de, ja, or zh.</p>
                </div>
              </div>
            </div>
          )}
        </section>
      </div>
    </AppShell>
  )
}
