'use client'

import React, { useEffect, useState } from 'react'
import Link from 'next/link'
import { usePathname, useRouter } from 'next/navigation'
import {
  Database,
  FileText,
  GitBranch,
  GraduationCap,
  LogIn,
  LogOut,
  Menu,
  MessageSquare,
  Sparkles,
  Users,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from '@/components/ui/sheet'
import { cn } from '@/lib/utils'

export interface NavItem {
  label: string
  href: string
  description: string
  group: 'Chat' | 'Studio'
  icon: React.ComponentType<{ className?: string }>
  accent: string
}

export const NAV_ITEMS: NavItem[] = [
  {
    label: 'AI Chat',
    href: '/',
    description: 'Multi-model chat with history',
    group: 'Chat',
    icon: MessageSquare,
    accent: 'text-indigo-400',
  },
  {
    label: 'Character Chat',
    href: '/character-chat',
    description: 'Custom AI personas',
    group: 'Chat',
    icon: Users,
    accent: 'text-violet-400',
  },
  {
    label: 'Course Guidance',
    href: '/course-guidance',
    description: 'Skills, syllabus & quiz',
    group: 'Studio',
    icon: GraduationCap,
    accent: 'text-sky-400',
  },
  {
    label: 'Summarizer',
    href: '/summarizer',
    description: 'Web, YouTube & blogs',
    group: 'Studio',
    icon: FileText,
    accent: 'text-amber-400',
  },
  {
    label: 'Database Chat',
    href: '/db-chat',
    description: 'Read-only SQL assistant',
    group: 'Studio',
    icon: Database,
    accent: 'text-emerald-400',
  },
  {
    label: 'Flowchart Maker',
    href: '/flowchart-generator',
    description: 'Logic to visual diagram',
    group: 'Studio',
    icon: GitBranch,
    accent: 'text-rose-400',
  },
]

interface StoredUser {
  username: string
  token?: string
  userId?: number
}

interface AppShellProps {
  title: string
  subtitle?: string
  badge?: React.ReactNode
  actions?: React.ReactNode
  children: React.ReactNode
  /** When true, main fills viewport height without extra outer scrolling (ideal for chat pages). */
  fullHeight?: boolean
  /** Optional override for logout (e.g. home page resets local React state too). */
  onLogout?: () => void
  /** Optional override for displaying demo state. */
  isDemo?: boolean
}

export default function AppShell({
  title,
  subtitle,
  badge,
  actions,
  children,
  fullHeight = false,
  onLogout,
  isDemo,
}: AppShellProps) {
  const pathname = usePathname()
  const router = useRouter()
  const [user, setUser] = useState<StoredUser | null>(null)
  const [mobileOpen, setMobileOpen] = useState(false)

  useEffect(() => {
    try {
      const raw = localStorage.getItem('user')
      if (raw) {
        setUser(JSON.parse(raw) as StoredUser)
      }
    } catch {
      setUser(null)
    }
  }, [pathname])

  const demoMode = isDemo ?? (Boolean(user) && !user?.token)

  const handleLogout = () => {
    localStorage.removeItem('user')
    setUser(null)
    setMobileOpen(false)
    if (onLogout) {
      onLogout()
    } else {
      router.push('/')
    }
  }

  const chatItems = NAV_ITEMS.filter((item) => item.group === 'Chat')
  const studioItems = NAV_ITEMS.filter((item) => item.group === 'Studio')

  const SidebarContent = (
    <div className="flex h-full flex-col bg-[#0d0d10]">
      {/* Brand */}
      <div className="flex h-14 items-center gap-2.5 border-b border-white/[0.06] px-4">
        <Link
          href="/"
          onClick={() => setMobileOpen(false)}
          className="flex items-center gap-2.5 transition-opacity hover:opacity-90"
        >
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-500 to-violet-600 shadow-sm shadow-indigo-500/30">
            <Sparkles className="h-4 w-4 text-white" />
          </div>
          <div className="flex items-center gap-2">
            <span className="text-sm font-semibold tracking-tight text-white">AI Mitra</span>
            <span className="rounded border border-white/[0.08] bg-white/[0.04] px-1.5 py-0.5 font-mono text-[10px] text-zinc-400">
              v2
            </span>
          </div>
        </Link>
      </div>

      {/* Navigation */}
      <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-4">
        <div>
          <p className="mb-1.5 px-2.5 text-[11px] font-medium uppercase tracking-wider text-zinc-500">
            Conversations
          </p>
          <div className="space-y-0.5">
            {chatItems.map((item) => {
              const active = pathname === item.href
              const Icon = item.icon
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={() => setMobileOpen(false)}
                  className={cn(
                    'group flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm transition-colors',
                    active
                      ? 'bg-white/[0.08] font-medium text-white shadow-[inset_0_0_0_1px_rgba(255,255,255,0.06)]'
                      : 'text-zinc-400 hover:bg-white/[0.04] hover:text-zinc-200'
                  )}
                >
                  <Icon className={cn('h-4 w-4 shrink-0', active ? item.accent : 'text-zinc-500 group-hover:text-zinc-300')} />
                  <span className="truncate">{item.label}</span>
                </Link>
              )
            })}
          </div>
        </div>

        <div>
          <p className="mb-1.5 px-2.5 text-[11px] font-medium uppercase tracking-wider text-zinc-500">
            Studio Tools
          </p>
          <div className="space-y-0.5">
            {studioItems.map((item) => {
              const active = pathname === item.href
              const Icon = item.icon
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={() => setMobileOpen(false)}
                  className={cn(
                    'group flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm transition-colors',
                    active
                      ? 'bg-white/[0.08] font-medium text-white shadow-[inset_0_0_0_1px_rgba(255,255,255,0.06)]'
                      : 'text-zinc-400 hover:bg-white/[0.04] hover:text-zinc-200'
                  )}
                >
                  <Icon className={cn('h-4 w-4 shrink-0', active ? item.accent : 'text-zinc-500 group-hover:text-zinc-300')} />
                  <span className="truncate">{item.label}</span>
                </Link>
              )
            })}
          </div>
        </div>
      </nav>

      {/* Account Footer */}
      <div className="border-t border-white/[0.06] p-3">
        {user ? (
          <div className="flex items-center gap-2.5 rounded-lg bg-white/[0.03] px-2.5 py-2">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-indigo-500/20 text-xs font-semibold text-indigo-300 ring-1 ring-indigo-500/30">
              {user.username.charAt(0).toUpperCase()}
            </div>
            <div className="min-w-0 flex-1">
              <p className="truncate text-xs font-medium text-zinc-100">{user.username}</p>
              <p className="text-[11px] text-zinc-500">{demoMode ? 'Demo session' : 'Signed in'}</p>
            </div>
            <Button
              variant="ghost"
              size="icon"
              onClick={handleLogout}
              title="Sign out"
              className="h-7 w-7 text-zinc-400 hover:bg-white/[0.08] hover:text-white"
            >
              <LogOut className="h-3.5 w-3.5" />
            </Button>
          </div>
        ) : (
          <Link href="/" onClick={() => setMobileOpen(false)}>
            <Button
              variant="outline"
              size="sm"
              className="w-full justify-center gap-2 border-white/[0.1] bg-white/[0.03] text-zinc-200 hover:bg-white/[0.07]"
            >
              <LogIn className="h-3.5 w-3.5" />
              Sign in
            </Button>
          </Link>
        )}
      </div>
    </div>
  )

  return (
    <div className={cn('relative flex bg-[#09090b] text-zinc-100', fullHeight ? 'h-screen overflow-hidden' : 'min-h-screen')}>
      {/* Subtle static ambient top light */}
      <div className="bg-studio-glow pointer-events-none fixed inset-0 z-0" />

      {/* Desktop Sidebar */}
      <aside className="relative z-20 hidden w-[244px] shrink-0 border-r border-white/[0.07] lg:block">
        <div className="sticky top-0 h-screen">{SidebarContent}</div>
      </aside>

      {/* Main Column */}
      <div className={cn('relative z-10 flex min-w-0 flex-1 flex-col', fullHeight && 'h-screen overflow-hidden')}>
        {/* Top Bar */}
        <header className="sticky top-0 z-20 flex h-14 shrink-0 items-center justify-between gap-3 border-b border-white/[0.07] bg-[#09090b]/85 px-4 backdrop-blur-md lg:px-6">
          <div className="flex min-w-0 items-center gap-3">
            {/* Mobile Drawer Trigger */}
            <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
              <SheetTrigger asChild>
                <Button
                  variant="ghost"
                  size="icon"
                  className="h-8 w-8 shrink-0 text-zinc-300 hover:bg-white/[0.06] lg:hidden"
                  aria-label="Open navigation"
                >
                  <Menu className="h-4 w-4" />
                </Button>
              </SheetTrigger>
              <SheetContent side="left" className="w-[260px] border-white/[0.08] bg-[#0d0d10] p-0">
                <SheetTitle className="sr-only">AI Mitra Navigation</SheetTitle>
                {SidebarContent}
              </SheetContent>
            </Sheet>

            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <h1 className="truncate text-sm font-semibold tracking-tight text-white lg:text-[15px]">
                  {title}
                </h1>
                {badge}
              </div>
              {subtitle && <p className="hidden truncate text-xs text-zinc-500 sm:block">{subtitle}</p>}
            </div>
          </div>

          {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
        </header>

        {/* Page Body */}
        <main className={cn('min-w-0 flex-1', fullHeight ? 'overflow-hidden' : 'overflow-y-auto')}>
          {children}
        </main>
      </div>
    </div>
  )
}
