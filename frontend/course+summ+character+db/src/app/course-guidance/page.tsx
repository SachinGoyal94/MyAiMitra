'use client'

import React, { useState, useEffect } from 'react'
import {
  AlertCircle,
  BookOpen,
  Check,
  Copy,
  Download,
  FileText,
  GraduationCap,
  HelpCircle,
  Loader2,
  Sparkles,
  Target,
  Wifi,
  WifiOff,
} from 'lucide-react'
import { BACKEND_URLS } from '@/config/backend_urls'
import AppShell from '@/components/AppShell'
import MarkdownText from '@/components/MarkdownText'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'

interface CourseData {
  course: string
  skills_analysis: string
  content: string
  quiz: string
  complete?: boolean
}

const SAMPLE_TOPICS = [
  'System Design',
  'Full-Stack TypeScript',
  'Applied Machine Learning',
  'SQL & Database Internals',
]

export default function CourseGuidancePage() {
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [courseData, setCourseData] = useState<CourseData | null>(null)
  const [mockMode, setMockMode] = useState(false)
  const [backendStatus, setBackendStatus] = useState<'checking' | 'online' | 'offline'>('checking')
  const [copied, setCopied] = useState(false)
  const [progress, setProgress] = useState(0)
  const [courseName, setCourseName] = useState('')

  const API_BASE = BACKEND_URLS.COURSE_GUIDANCE

  useEffect(() => {
    if (!API_BASE) {
      setBackendStatus('offline')
      return
    }
    const check = async () => {
      try {
        const res = await fetch(`${API_BASE}/health`, {
          headers: { Accept: 'application/json' },
          signal: AbortSignal.timeout(3000),
        })
        setBackendStatus(res.ok ? 'online' : 'offline')
      } catch (err) {
        const timedOut = err instanceof Error && err.name === 'AbortError'
        setBackendStatus(timedOut ? 'online' : 'offline')
      }
    }
    check()
  }, [API_BASE])

  useEffect(() => {
    if (!isLoading) return
    const timer = setInterval(() => {
      setProgress((prev) => (prev < 92 ? prev + Math.random() * 8 : prev))
    }, 600)
    return () => clearInterval(timer)
  }, [isLoading])

  const generateCourse = async (topicOverride?: string) => {
    const topic = (topicOverride ?? courseName).trim()
    if (!topic || isLoading) return
    if (topicOverride) setCourseName(topicOverride)

    setIsLoading(true)
    setProgress(8)
    setError(null)

    try {
      let data: Partial<CourseData>
      if (mockMode) {
        await new Promise((resolve) => setTimeout(resolve, 900))
        data = {
          course: topic,
          skills_analysis: `## Skills Roadmap: ${topic}\n\n### Foundation\n- Core terminology, mental models, and environment setup\n- Reading official docs and debugging systematically\n\n### Job-Ready\n- Designing clean, testable workflows around **${topic}**\n- Measuring performance, reliability, and edge cases\n\n### Advanced\n- Trade-off analysis across scale, latency, and cost\n- Leading architecture reviews and mentoring peers`,
          content: `## Curriculum Modules\n\n### Module 1 — Foundations\n- Core principles with concrete examples\n- Hands-on starter exercise\n\n### Module 2 — Practical Patterns\n- Combining core concepts in a realistic project\n- Common failure modes and how to avoid them\n\n### Module 3 — Production Craft\n- Testing, observability, and security basics\n- Deployment checklist and portfolio capstone`,
          quiz: `## Self-Check Quiz\n\n1. **What is the most effective way to retain ${topic}?**\n   - A) Reading theory only\n   - B) Combining concepts with hands-on projects\n   - C) Memorizing definitions\n   - **Answer:** B\n\n2. **What should come before optimizing a solution?**\n   - A) Rewriting in a new language\n   - B) Measuring the actual bottleneck\n   - C) Adding caching everywhere\n   - **Answer:** B`,
          complete: true,
        }
      } else {
        const controller = new AbortController()
        const timeoutId = setTimeout(() => controller.abort(), 600000)
        try {
          const response = await fetch(`${API_BASE}/generate/course`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ course: topic }),
            signal: controller.signal,
          })
          clearTimeout(timeoutId)
          if (!response.ok) {
            const errorData = await response.json().catch(() => ({}))
            throw new Error(
              (typeof errorData.detail === 'string' && errorData.detail) ||
                `HTTP ${response.status}: ${response.statusText}`
            )
          }
          data = await response.json()
        } catch (err) {
          clearTimeout(timeoutId)
          throw err
        }
      }

      setProgress(100)
      setCourseData({
        course: data.course || topic,
        skills_analysis: data.skills_analysis || '',
        content: data.content || '',
        quiz: data.quiz || '',
        complete: data.complete,
      })
    } catch (err) {
      if (err instanceof Error && err.name === 'AbortError') {
        setError('Generation timed out after 10 minutes. Try a narrower topic or Demo mode.')
      } else {
        setError(err instanceof Error ? err.message : 'Failed to generate course.')
      }
    } finally {
      setIsLoading(false)
      setProgress(0)
    }
  }

  const combinedMarkdown = courseData
    ? `# ${courseData.course}\n\n## Skills Analysis\n\n${courseData.skills_analysis}\n\n## Course Content\n\n${courseData.content}\n\n## Quiz\n\n${courseData.quiz}`
    : ''

  const handleDownload = () => {
    if (!courseData) return
    const blob = new Blob([combinedMarkdown], { type: 'text/markdown' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${courseName.trim().replace(/\s+/g, '_') || 'course'}.md`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  }

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(combinedMarkdown)
      setCopied(true)
      setTimeout(() => setCopied(false), 1800)
    } catch {
      setError('Failed to copy to clipboard.')
    }
  }

  const statusBadge = mockMode ? (
    <Badge className="border-amber-500/25 bg-amber-500/10 text-[11px] text-amber-300 hover:bg-amber-500/10">
      Demo
    </Badge>
  ) : backendStatus === 'online' ? (
    <Badge className="gap-1 border-emerald-500/25 bg-emerald-500/10 text-[11px] text-emerald-300 hover:bg-emerald-500/10">
      <Wifi className="h-3 w-3" />
      Online
    </Badge>
  ) : backendStatus === 'checking' ? (
    <Badge className="gap-1 border-white/[0.1] bg-white/[0.04] text-[11px] text-zinc-400 hover:bg-white/[0.04]">
      <Loader2 className="h-3 w-3 animate-spin" />
      Checking
    </Badge>
  ) : (
    <Badge className="gap-1 border-red-500/25 bg-red-500/10 text-[11px] text-red-300 hover:bg-red-500/10">
      <WifiOff className="h-3 w-3" />
      Offline
    </Badge>
  )

  return (
    <AppShell
      title="Course Guidance"
      subtitle="Skills roadmap, structured syllabus, and quiz generator"
      badge={statusBadge}
      actions={
        <Button
          variant="outline"
          size="sm"
          onClick={() => setMockMode((m) => !m)}
          disabled={isLoading}
          className={`h-8 text-xs ${
            mockMode
              ? 'border-amber-500/30 bg-amber-500/10 text-amber-300 hover:bg-amber-500/20'
              : 'border-white/[0.1] bg-white/[0.03] text-zinc-300 hover:bg-white/[0.07]'
          }`}
        >
          {mockMode ? 'Switch to Live' : 'Use Demo Mode'}
        </Button>
      }
    >
      <div className="mx-auto max-w-5xl space-y-6 px-4 py-6 lg:px-8 lg:py-8">
        {/* Input Workbench */}
        <section className="rounded-2xl border border-white/[0.08] bg-[#111114] p-5 lg:p-6">
          <div className="flex flex-col gap-3 sm:flex-row">
            <Input
              value={courseName}
              onChange={(e) => setCourseName(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && generateCourse()}
              disabled={isLoading}
              placeholder="Enter any subject — e.g., Distributed Systems, Next.js, Data Science"
              className="h-11 flex-1 border-white/[0.1] bg-[#09090b] text-sm text-white placeholder:text-zinc-500 focus-visible:border-indigo-500"
            />
            <Button
              onClick={() => generateCourse()}
              disabled={isLoading || !courseName.trim()}
              className="h-11 shrink-0 bg-indigo-600 px-6 text-white hover:bg-indigo-500"
            >
              {isLoading ? (
                <>
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                  Generating...
                </>
              ) : (
                <>
                  <Sparkles className="mr-2 h-4 w-4" />
                  Generate Course
                </>
              )}
            </Button>
          </div>

          <div className="mt-3.5 flex flex-wrap items-center gap-2">
            <span className="text-xs text-zinc-500">Try:</span>
            {SAMPLE_TOPICS.map((topic) => (
              <button
                key={topic}
                type="button"
                onClick={() => setCourseName(topic)}
                disabled={isLoading}
                className="rounded-full border border-white/[0.08] bg-white/[0.02] px-3 py-1 text-xs text-zinc-400 transition-colors hover:border-white/[0.16] hover:text-zinc-100"
              >
                {topic}
              </button>
            ))}
          </div>

          {!mockMode && backendStatus === 'offline' && (
            <div className="mt-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-500/20 bg-amber-500/5 px-3.5 py-2.5 text-xs text-amber-200">
              <span>
                The Course Guidance backend appears offline or is still starting up. You can preview instant results in Demo Mode.
              </span>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setMockMode(true)}
                className="h-7 border-amber-500/30 bg-amber-500/10 text-xs text-amber-200 hover:bg-amber-500/20"
              >
                Enable Demo
              </Button>
            </div>
          )}

          {isLoading && (
            <div className="mt-5 space-y-2">
              <div className="flex items-center justify-between text-xs text-zinc-400">
                <span>
                  {mockMode
                    ? 'Building sample curriculum...'
                    : progress < 35
                      ? 'Step 1/3: Analyzing market skills...'
                      : progress < 70
                        ? 'Step 2/3: Drafting modules and projects...'
                        : 'Step 3/3: Creating assessment quiz...'}
                </span>
                <span className="font-mono text-zinc-500">{Math.round(progress)}%</span>
              </div>
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/[0.06]">
                <div
                  className="h-full rounded-full bg-indigo-500 transition-all duration-500"
                  style={{ width: `${progress}%` }}
                />
              </div>
            </div>
          )}

          {error && (
            <div className="mt-4 flex items-start gap-2.5 rounded-xl border border-red-500/25 bg-red-500/10 px-3.5 py-2.5 text-xs text-red-300">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}
        </section>

        {/* Output */}
        {courseData ? (
          <section className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-lg font-semibold text-white">{courseData.course}</h2>
                {courseData.complete === false && (
                  <p className="text-xs text-amber-400">
                    Partial result returned — some sections timed out. Re-run to regenerate.
                  </p>
                )}
              </div>
              <div className="flex items-center gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={handleCopy}
                  className="h-8 gap-1.5 border-white/[0.1] bg-white/[0.03] text-xs text-zinc-200 hover:bg-white/[0.07]"
                >
                  {copied ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
                  {copied ? 'Copied' : 'Copy Markdown'}
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={handleDownload}
                  className="h-8 gap-1.5 border-white/[0.1] bg-white/[0.03] text-xs text-zinc-200 hover:bg-white/[0.07]"
                >
                  <Download className="h-3.5 w-3.5" />
                  Download .md
                </Button>
              </div>
            </div>

            <Tabs defaultValue="skills" className="w-full">
              <TabsList className="grid w-full grid-cols-3 border border-white/[0.08] bg-[#111114] p-1 sm:w-auto sm:inline-grid">
                <TabsTrigger value="skills" className="gap-1.5 text-xs data-[state=active]:bg-white/[0.1] data-[state=active]:text-white">
                  <Target className="h-3.5 w-3.5" />
                  Skills Analysis
                </TabsTrigger>
                <TabsTrigger value="content" className="gap-1.5 text-xs data-[state=active]:bg-white/[0.1] data-[state=active]:text-white">
                  <FileText className="h-3.5 w-3.5" />
                  Course Content
                </TabsTrigger>
                <TabsTrigger value="quiz" className="gap-1.5 text-xs data-[state=active]:bg-white/[0.1] data-[state=active]:text-white">
                  <HelpCircle className="h-3.5 w-3.5" />
                  Quiz
                </TabsTrigger>
              </TabsList>

              <TabsContent value="skills" className="mt-4 rounded-2xl border border-white/[0.08] bg-[#111114] p-6">
                <MarkdownText content={courseData.skills_analysis} />
              </TabsContent>
              <TabsContent value="content" className="mt-4 rounded-2xl border border-white/[0.08] bg-[#111114] p-6">
                <MarkdownText content={courseData.content} />
              </TabsContent>
              <TabsContent value="quiz" className="mt-4 rounded-2xl border border-white/[0.08] bg-[#111114] p-6">
                <MarkdownText content={courseData.quiz} />
              </TabsContent>
            </Tabs>
          </section>
        ) : (
          <section className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            {[
              { icon: Target, title: 'Skills Analysis', desc: 'Foundation, job-ready, and advanced skills mapped to real demand.' },
              { icon: BookOpen, title: 'Full Curriculum', desc: 'Progressive modules, hands-on projects, and curated references.' },
              { icon: GraduationCap, title: 'Assessment Quiz', desc: 'Multi-level questions with answers and clear explanations.' },
            ].map(({ icon: Icon, title, desc }) => (
              <div key={title} className="rounded-2xl border border-white/[0.07] bg-[#111114]/60 p-5">
                <Icon className="mb-3 h-4 w-4 text-sky-400" />
                <h3 className="text-sm font-medium text-white">{title}</h3>
                <p className="mt-1 text-xs leading-relaxed text-zinc-500">{desc}</p>
              </div>
            ))}
          </section>
        )}
      </div>
    </AppShell>
  )
}
