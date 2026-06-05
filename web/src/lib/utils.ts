import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'

export function cn(...inputs: ClassValue[]) { return twMerge(clsx(inputs)) }

export function fmtDate(s: string) {
  if (!s) return '—'
  return new Date(s).toLocaleString('en-US', { month:'short', day:'numeric', hour:'2-digit', minute:'2-digit' })
}

export function statusColor(s: string) {
  const m: Record<string,string> = {
    running:'bg-emerald-100 text-emerald-700', active:'bg-emerald-100 text-emerald-700',
    available:'bg-emerald-100 text-emerald-700', ACTIVE:'bg-emerald-100 text-emerald-700',
    RUNNING:'bg-emerald-100 text-emerald-700', SUCCEEDED:'bg-emerald-100 text-emerald-700',
    stopped:'bg-slate-100 text-slate-600', STOPPED:'bg-slate-100 text-slate-600',
    DISABLED:'bg-slate-100 text-slate-600',
    pending:'bg-amber-100 text-amber-700', creating:'bg-amber-100 text-amber-700',
    PENDING:'bg-amber-100 text-amber-700', CREATE_IN_PROGRESS:'bg-amber-100 text-amber-700',
    error:'bg-red-100 text-red-700', FAILED:'bg-red-100 text-red-700',
    CREATE_FAILED:'bg-red-100 text-red-700',
    CREATE_COMPLETE:'bg-emerald-100 text-emerald-700',
    ENABLED:'bg-emerald-100 text-emerald-700',
  }
  return m[s] ?? 'bg-slate-100 text-slate-600'
}

export function shortId(id: string) { return id.split('-').slice(-1)[0] ?? id }
