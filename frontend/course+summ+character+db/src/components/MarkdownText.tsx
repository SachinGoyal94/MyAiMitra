'use client'

import React, { useState } from 'react'
import { Check, Copy } from 'lucide-react'
import { cn } from '@/lib/utils'

interface MarkdownTextProps {
  content: string
  className?: string
}

function CodeBlock({ code, language }: { code: string; language?: string }) {
  const [copied, setCopied] = useState(false)

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(code)
      setCopied(true)
      setTimeout(() => setCopied(false), 1800)
    } catch {
      // ignore clipboard errors in restricted contexts
    }
  }

  return (
    <div className="my-3 overflow-hidden rounded-lg border border-white/[0.08] bg-[#0a0a0d]">
      <div className="flex items-center justify-between border-b border-white/[0.06] bg-white/[0.02] px-3 py-1.5">
        <span className="font-mono text-[11px] uppercase tracking-wider text-zinc-500">
          {language || 'code'}
        </span>
        <button
          type="button"
          onClick={handleCopy}
          className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] text-zinc-400 transition-colors hover:bg-white/[0.06] hover:text-zinc-200"
        >
          {copied ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
          {copied ? 'Copied' : 'Copy'}
        </button>
      </div>
      <pre className="overflow-x-auto p-3.5 text-[13px] leading-relaxed text-zinc-200">
        <code className="font-mono">{code}</code>
      </pre>
    </div>
  )
}

/** Renders inline bold, italic, and code spans safely without dangerouslySetInnerHTML. */
function renderInline(text: string, keyPrefix: string): React.ReactNode[] {
  const pattern = /(`[^`]+`|\*\*[^*]+\*\*|__[^_]+__|\*[^*\n]+\*)/g
  const parts = text.split(pattern)
  return parts.map((part, idx) => {
    const key = `${keyPrefix}-${idx}`
    if (part.startsWith('`') && part.endsWith('`') && part.length >= 2) {
      return (
        <code
          key={key}
          className="rounded border border-white/[0.08] bg-white/[0.06] px-1.5 py-0.5 font-mono text-[0.86em] text-indigo-200"
        >
          {part.slice(1, -1)}
        </code>
      )
    }
    if (
      (part.startsWith('**') && part.endsWith('**') && part.length >= 4) ||
      (part.startsWith('__') && part.endsWith('__') && part.length >= 4)
    ) {
      return (
        <strong key={key} className="font-semibold text-zinc-100">
          {part.slice(2, -2)}
        </strong>
      )
    }
    if (part.startsWith('*') && part.endsWith('*') && part.length >= 2) {
      return (
        <em key={key} className="italic text-zinc-200">
          {part.slice(1, -1)}
        </em>
      )
    }
    return <React.Fragment key={key}>{part}</React.Fragment>
  })
}

export default function MarkdownText({ content, className }: MarkdownTextProps) {
  const blocks: React.ReactNode[] = []
  const text = (content || '').replace(/\r\n/g, '\n')
  const fenceSplit = text.split(/(```[\s\S]*?```)/g)

  fenceSplit.forEach((segment, segIdx) => {
    if (segment.startsWith('```') && segment.endsWith('```') && segment.length >= 6) {
      const inner = segment.slice(3, -3)
      const firstNewline = inner.indexOf('\n')
      const language = firstNewline >= 0 ? inner.slice(0, firstNewline).trim() : ''
      const code = (firstNewline >= 0 ? inner.slice(firstNewline + 1) : inner).replace(/\n$/, '')
      blocks.push(<CodeBlock key={`code-${segIdx}`} language={language} code={code} />)
      return
    }

    const lines = segment.split('\n')
    let i = 0
    while (i < lines.length) {
      const line = lines[i]
      const trimmed = line.trim()

      if (!trimmed) {
        i++
        continue
      }

      if (/^---+$/.test(trimmed) || /^\*\*\*+$/.test(trimmed)) {
        blocks.push(<hr key={`hr-${segIdx}-${i}`} className="my-4 border-white/[0.08]" />)
        i++
        continue
      }

      const headingMatch = trimmed.match(/^(#{1,4})\s+(.+)$/)
      if (headingMatch) {
        const level = headingMatch[1].length
        const body = headingMatch[2]
        const classes =
          level === 1
            ? 'mt-4 mb-2 text-lg font-semibold tracking-tight text-white'
            : level === 2
              ? 'mt-4 mb-1.5 text-base font-semibold tracking-tight text-white'
              : 'mt-3 mb-1 text-sm font-semibold text-zinc-100'
        blocks.push(
          <div key={`h-${segIdx}-${i}`} className={classes}>
            {renderInline(body, `h-${segIdx}-${i}`)}
          </div>
        )
        i++
        continue
      }

      if (trimmed.startsWith('>')) {
        const quoteLines: string[] = []
        while (i < lines.length && lines[i].trim().startsWith('>')) {
          quoteLines.push(lines[i].trim().replace(/^>\s?/, ''))
          i++
        }
        blocks.push(
          <blockquote
            key={`q-${segIdx}-${i}`}
            className="my-2.5 border-l-2 border-indigo-500/50 pl-3.5 text-zinc-300"
          >
            {renderInline(quoteLines.join(' '), `q-${segIdx}-${i}`)}
          </blockquote>
        )
        continue
      }

      if (/^([-*•])\s+/.test(trimmed)) {
        const items: string[] = []
        while (i < lines.length && /^([-*•])\s+/.test(lines[i].trim())) {
          items.push(lines[i].trim().replace(/^([-*•])\s+/, ''))
          i++
        }
        blocks.push(
          <ul key={`ul-${segIdx}-${i}`} className="my-2 space-y-1.5 pl-5 list-disc marker:text-zinc-500">
            {items.map((item, idx) => (
              <li key={idx} className="text-zinc-200/95 leading-relaxed">
                {renderInline(item, `li-${segIdx}-${i}-${idx}`)}
              </li>
            ))}
          </ul>
        )
        continue
      }

      if (/^\d+\.\s+/.test(trimmed)) {
        const items: string[] = []
        while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
          items.push(lines[i].trim().replace(/^\d+\.\s+/, ''))
          i++
        }
        blocks.push(
          <ol key={`ol-${segIdx}-${i}`} className="my-2 space-y-1.5 pl-5 list-decimal marker:text-zinc-500">
            {items.map((item, idx) => (
              <li key={idx} className="text-zinc-200/95 leading-relaxed">
                {renderInline(item, `oli-${segIdx}-${i}-${idx}`)}
              </li>
            ))}
          </ol>
        )
        continue
      }

      // Paragraph: group consecutive plain text lines
      const paraLines: string[] = []
      while (
        i < lines.length &&
        lines[i].trim() &&
        !/^(#{1,4}\s+|[-*•]\s+|\d+\.\s+|>|---+$|\*\*\*+$)/.test(lines[i].trim())
      ) {
        paraLines.push(lines[i])
        i++
      }
      blocks.push(
        <p key={`p-${segIdx}-${i}`} className="my-2 whitespace-pre-wrap leading-relaxed text-zinc-200/95">
          {renderInline(paraLines.join('\n'), `p-${segIdx}-${i}`)}
        </p>
      )
    }
  })

  return <div className={cn('text-sm break-words', className)}>{blocks}</div>
}
