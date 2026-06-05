import { useQuery } from '@tanstack/react-query'
import { useState, useEffect } from 'react'
import { dashboard } from '@/api/client'
import { PageHeader } from '@/components/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Spinner } from '@/components/ui/Spinner'
import { fmtDate } from '@/lib/utils'
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from 'recharts'

export default function Dashboard() {
  const [cpuHistory, setCpuHistory] = useState<{ t: number; v: number }[]>([])

  const { data: metrics } = useQuery({
    queryKey: ['host-metrics'],
    queryFn: dashboard.metrics,
    refetchInterval: 3000,
  })

  const { data: activity = [], isLoading: actLoading } = useQuery({
    queryKey: ['activity'],
    queryFn: dashboard.activity,
    refetchInterval: 10000,
  })

  useEffect(() => {
    if (metrics) {
      setCpuHistory(prev => [...prev, { t: Date.now(), v: metrics.cpu_pct }].slice(-40))
    }
  }, [metrics])

  function Bar({ pct, color }: { pct: number; color: string }) {
    return (
      <div className="w-full bg-slate-100 rounded-full h-2.5 overflow-hidden">
        <div className={`h-full rounded-full transition-all duration-500 ${color}`} style={{ width: `${Math.min(pct, 100)}%` }} />
      </div>
    )
  }

  const chartData = cpuHistory.map((d, i) => ({ i, cpu: +d.v.toFixed(1) }))

  return (
    <div>
      <PageHeader title="Dashboard" subtitle="LocalCloud host overview" />

      {!metrics ? (
        <div className="flex justify-center py-20"><Spinner /></div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
          <div className="card">
            <p className="text-xs font-semibold text-slate-400 uppercase tracking-wide mb-2">CPU Usage</p>
            <p className="text-3xl font-bold text-slate-800 mb-2">{metrics.cpu_pct.toFixed(1)}%</p>
            <Bar pct={metrics.cpu_pct} color="bg-blue-500" />
          </div>
          <div className="card">
            <p className="text-xs font-semibold text-slate-400 uppercase tracking-wide mb-2">Memory</p>
            <p className="text-3xl font-bold text-slate-800 mb-2">{metrics.mem_pct.toFixed(1)}%</p>
            <Bar pct={metrics.mem_pct} color="bg-violet-500" />
            <p className="text-xs text-slate-400 mt-1">{(metrics.mem_used / 1024).toFixed(1)} / {(metrics.mem_total / 1024).toFixed(1)} GB</p>
          </div>
          <div className="card">
            <p className="text-xs font-semibold text-slate-400 uppercase tracking-wide mb-2">Disk</p>
            <p className="text-3xl font-bold text-slate-800 mb-2">{metrics.disk_pct.toFixed(1)}%</p>
            <Bar pct={metrics.disk_pct} color="bg-amber-500" />
            <p className="text-xs text-slate-400 mt-1">{(metrics.disk_used / 1024).toFixed(1)} / {(metrics.disk_total / 1024).toFixed(1)} GB</p>
          </div>
        </div>
      )}

      <div className="card mb-6">
        <p className="text-sm font-semibold text-slate-600 mb-4">CPU History (live)</p>
        <ResponsiveContainer width="100%" height={180}>
          <LineChart data={chartData}>
            <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
            <XAxis dataKey="i" hide />
            <YAxis domain={[0, 100]} tickFormatter={v => `${v}%`} tick={{ fontSize: 11, fill: '#94a3b8' }} width={40} />
            <Tooltip formatter={(v: any) => [`${v}%`, 'CPU']} contentStyle={{ fontSize: 12, borderRadius: 8 }} />
            <Line type="monotone" dataKey="cpu" stroke="#3b82f6" strokeWidth={2} dot={false} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>

      <div className="card">
        <p className="text-sm font-semibold text-slate-600 mb-4">Recent Activity</p>
        {actLoading ? <Spinner /> : (
          <div className="divide-y divide-slate-50">
            {activity.slice(0, 15).map(a => (
              <div key={a.id} className="flex items-center gap-3 py-2.5">
                <Badge status={a.service} className="text-xs capitalize">{a.service}</Badge>
                <span className="text-sm text-slate-700 font-medium">{a.action}</span>
                <span className="text-sm text-slate-500 flex-1 truncate">{a.resource_name}</span>
                <Badge status={a.status} />
                <span className="text-xs text-slate-400 whitespace-nowrap">{fmtDate(a.created_at)}</span>
              </div>
            ))}
            {activity.length === 0 && <p className="text-sm text-slate-400 py-4 text-center">No recent activity</p>}
          </div>
        )}
      </div>
    </div>
  )
}
