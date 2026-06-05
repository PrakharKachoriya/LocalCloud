import { cn, statusColor } from '@/lib/utils'
export function Badge({ status, children, className }: { status?: string; children?: React.ReactNode; className?: string }) {
  return <span className={cn('badge', status ? statusColor(status) : '', className)}>{children ?? status}</span>
}
