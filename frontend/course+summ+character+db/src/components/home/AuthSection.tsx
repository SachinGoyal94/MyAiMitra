'use client'

import { useState } from 'react'
import Link from 'next/link'
import { motion, AnimatePresence } from 'framer-motion'
import {
  ArrowRight,
  Database,
  Eye,
  EyeOff,
  FileText,
  GitBranch,
  GraduationCap,
  Loader2,
  Lock,
  MessageSquare,
  Sparkles,
  User,
  Users,
  Zap,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'

interface AuthSectionProps {
  onLogin: (username: string, password: string) => Promise<void>
  onRegister: (username: string, password: string) => Promise<void>
  onMockLogin: () => void
  onClearError: () => void
  isLoading: boolean
  error: string | null
}

const FEATURES = [
  { icon: MessageSquare, title: 'Multi-Model Chat', desc: 'Switch Gemini & GPT-OSS live', href: '/', color: 'text-indigo-400' },
  { icon: Users, title: 'Character Chat', desc: 'Custom personas with memory', href: '/character-chat', color: 'text-violet-400' },
  { icon: GraduationCap, title: 'Course Guidance', desc: 'Syllabus, content & quiz', href: '/course-guidance', color: 'text-sky-400' },
  { icon: FileText, title: 'AI Summarizer', desc: 'Web pages, YouTube & blogs', href: '/summarizer', color: 'text-amber-400' },
  { icon: Database, title: 'Database Chat', desc: 'Safe read-only SQL queries', href: '/db-chat', color: 'text-emerald-400' },
  { icon: GitBranch, title: 'Flowchart Maker', desc: 'Logic to interactive diagram', href: '/flowchart-generator', color: 'text-rose-400' },
]

export default function AuthSection({
  onLogin,
  onRegister,
  onMockLogin,
  onClearError,
  isLoading,
  error,
}: AuthSectionProps) {
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)

  const switchMode = (next: 'login' | 'register') => {
    setMode(next)
    onClearError()
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (mode === 'login') {
      await onLogin(username, password)
    } else {
      await onRegister(username, password)
    }
  }

  return (
    <div className="relative min-h-screen overflow-hidden bg-[#09090b] text-zinc-100">
      {/* Subtle architectural background */}
      <div className="bg-studio-grid pointer-events-none fixed inset-0 opacity-60 [mask-image:radial-gradient(ellipse_75%_65%_at_50%_20%,#000_40%,transparent_100%)]" />
      <div className="bg-studio-glow pointer-events-none fixed inset-0" />

      {/* Top Nav */}
      <header className="relative z-10 mx-auto flex h-16 max-w-6xl items-center justify-between px-6">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-500 to-violet-600 shadow-sm shadow-indigo-500/30">
            <Sparkles className="h-4 w-4 text-white" />
          </div>
          <span className="text-sm font-semibold tracking-tight text-white">AI Mitra</span>
        </div>
        <div className="flex items-center gap-2">
          <Button
            variant="ghost"
            size="sm"
            onClick={onMockLogin}
            className="text-zinc-300 hover:bg-white/[0.06] hover:text-white"
          >
            <Zap className="mr-1.5 h-3.5 w-3.5 text-amber-400" />
            Try Demo
          </Button>
        </div>
      </header>

      {/* Main Split Hero */}
      <main className="relative z-10 mx-auto grid max-w-6xl items-center gap-12 px-6 py-10 lg:grid-cols-[1.15fr_0.85fr] lg:py-16">
        {/* Left: Editorial copy + Feature Grid */}
        <motion.div
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }}
        >
          <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-indigo-500/25 bg-indigo-500/10 px-3 py-1 text-xs font-medium text-indigo-300">
            <span className="h-1.5 w-1.5 rounded-full bg-indigo-400" />
            Six specialized AI tools, one workspace
          </div>

          <h1 className="text-4xl font-semibold leading-[1.08] tracking-tight text-white sm:text-5xl lg:text-[3.5rem]">
            Build, learn, and query
            <span className="block bg-gradient-to-r from-indigo-300 via-violet-300 to-zinc-100 bg-clip-text text-transparent">
              from one fast studio.
            </span>
          </h1>

          <p className="mt-5 max-w-xl text-base leading-relaxed text-zinc-400">
            Chat across live Gemini and GPT-OSS models, design persistent characters, generate full
            courses, turn links into summaries or blogs, inspect MySQL databases safely, and draw
            interactive flowcharts.
          </p>

          {/* Compact Tool Bento */}
          <div className="mt-9 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
            {FEATURES.map(({ icon: Icon, title, desc, href, color }) => (
              <Link
                key={title}
                href={href}
                className="group flex items-start gap-3 rounded-xl border border-white/[0.07] bg-white/[0.02] p-3.5 transition-colors hover:border-white/[0.14] hover:bg-white/[0.045]"
              >
                <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-white/[0.06] bg-white/[0.03]">
                  <Icon className={`h-4 w-4 ${color}`} />
                </div>
                <div className="min-w-0">
                  <p className="text-sm font-medium text-zinc-100 group-hover:text-white">{title}</p>
                  <p className="text-xs text-zinc-500">{desc}</p>
                </div>
              </Link>
            ))}
          </div>
        </motion.div>

        {/* Right: Auth Card */}
        <motion.div
          initial={{ opacity: 0, y: 18 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.45, delay: 0.08, ease: [0.22, 1, 0.36, 1] }}
          className="w-full max-w-md justify-self-center lg:justify-self-end"
        >
          <div className="rounded-2xl border border-white/[0.09] bg-[#111114]/90 p-7 shadow-2xl shadow-black/50 backdrop-blur-xl">
            {/* Segmented Mode Switch */}
            <div className="mb-6 grid grid-cols-2 rounded-lg border border-white/[0.07] bg-[#09090b] p-1">
              <button
                type="button"
                onClick={() => switchMode('login')}
                className={`rounded-md py-2 text-sm font-medium transition-colors ${
                  mode === 'login' ? 'bg-white/[0.1] text-white' : 'text-zinc-400 hover:text-zinc-200'
                }`}
              >
                Sign In
              </button>
              <button
                type="button"
                onClick={() => switchMode('register')}
                className={`rounded-md py-2 text-sm font-medium transition-colors ${
                  mode === 'register' ? 'bg-white/[0.1] text-white' : 'text-zinc-400 hover:text-zinc-200'
                }`}
              >
                Create Account
              </button>
            </div>

            <div className="mb-5">
              <h2 className="text-lg font-semibold tracking-tight text-white">
                {mode === 'login' ? 'Welcome back' : 'Start your workspace'}
              </h2>
              <p className="mt-1 text-sm text-zinc-400">
                {mode === 'login'
                  ? 'Sign in to access your saved chats and characters.'
                  : 'Create an account (username 3–32 chars, password 8+ chars).'}
              </p>
            </div>

            <form onSubmit={handleSubmit} className="space-y-4">
              <div className="space-y-1.5">
                <Label htmlFor="auth-username" className="text-xs font-medium text-zinc-300">
                  Username
                </Label>
                <div className="relative">
                  <User className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-500" />
                  <Input
                    id="auth-username"
                    type="text"
                    autoComplete="username"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    placeholder="your_username"
                    className="h-10 border-white/[0.1] bg-[#09090b] pl-9 text-white placeholder:text-zinc-600 focus-visible:border-indigo-500 focus-visible:ring-indigo-500/30"
                  />
                </div>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="auth-password" className="text-xs font-medium text-zinc-300">
                  Password
                </Label>
                <div className="relative">
                  <Lock className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-500" />
                  <Input
                    id="auth-password"
                    type={showPassword ? 'text' : 'password'}
                    autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••"
                    className="h-10 border-white/[0.1] bg-[#09090b] pl-9 pr-10 text-white placeholder:text-zinc-600 focus-visible:border-indigo-500 focus-visible:ring-indigo-500/30"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-zinc-500 transition-colors hover:text-zinc-300"
                  >
                    {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
              </div>

              <AnimatePresence mode="wait">
                {error && (
                  <motion.div
                    initial={{ opacity: 0, y: -4 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -4 }}
                    className="rounded-lg border border-red-500/25 bg-red-500/10 px-3 py-2.5 text-xs leading-relaxed text-red-300"
                  >
                    {error}
                  </motion.div>
                )}
              </AnimatePresence>

              <Button
                type="submit"
                disabled={isLoading || !username.trim() || !password}
                className="h-10 w-full bg-indigo-600 font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
              >
                {isLoading ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <>
                    {mode === 'login' ? 'Sign In' : 'Create Account'}
                    <ArrowRight className="ml-1.5 h-4 w-4" />
                  </>
                )}
              </Button>
            </form>

            <div className="my-5 flex items-center gap-3">
              <div className="h-px flex-1 bg-white/[0.07]" />
              <span className="text-[11px] uppercase tracking-wider text-zinc-500">or</span>
              <div className="h-px flex-1 bg-white/[0.07]" />
            </div>

            <Button
              type="button"
              variant="outline"
              onClick={onMockLogin}
              className="h-10 w-full border-white/[0.1] bg-white/[0.02] text-zinc-200 hover:bg-white/[0.06] hover:text-white"
            >
              <Zap className="mr-2 h-4 w-4 text-amber-400" />
              Explore in Demo Mode
            </Button>
          </div>
        </motion.div>
      </main>
    </div>
  )
}
