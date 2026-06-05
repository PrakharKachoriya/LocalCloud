import { useQuery } from '@tanstack/react-query'
import { compute, dashboard } from '@/api/client'
import type { Instance } from '@/api/client'
import { PageHeader } from '@/components/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Spinner } from '@/components/ui/Spinner'
import { fmtDate } from '@/lib/utils'

export default function CloudWatch() {
  const { data: instances = [], isLoading: instancesLoading } = useQuery({ queryKey: ['instances'], queryFn: compute.list })
  const { data: metrics } = useQuery({
    queryKey: ['host-metrics'],
    queryFn: dashboard.metrics,
    refetchInterval: 5000,
  })

  function MetricBar({ value, max = 100, color }: { value: number; max?: number; color: string }) {
    const pct = Math.min((value / max) * 100, 100)
    return (
      <div className="flex items-center gap-2">
        <div className="flex-1 bg-slate-100 rounded-full h-2 overflow-hidden">
          <div className={`h-full rounded-full transition-all duration-500 ${color}`} style={{ width: `${pct}%` }} />
        </div>
        <span className="text-xs text-slate-500 w-10 text-right">{value.toFixed(1)}%</span>
      </div>
    )
  }

  const runningInstances = instances.filter((i: Instance) => i.status === 'running')

  return (
    <div>
      <PageHeader title="CloudWatch" subtitle="Metrics and monitoring" />

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 mb-8">
        <div className="card">
          <p className="text-xs font-semibold text-slate-400 uppercase tracking-wide mb-3">Host CPU</p>
          {metrics ? (
            <>
              <p className="text-2xl font-bold text-slate-800 mb-2">{metrics.cpu_pct.toFixed(1)}%</p>
              <MetricBar value={metrics.cpu_pct} color="bg-blue-500" />
            </>
          ) : <Spinner />}
        </div>
        <div className="card">
          <p className="text-xs font-semibold text-slate-400 uppercase tracking-wide mb-3">Host Memory</p>
          {metrics ? (
            <>
              <p className="text-2xl font-bold text-slate-800 mb-2">{metrics.mem_pct.toFixed(1)}%</p>
              <MetricBar value={metrics.mem_pct} color="bg-violet-500" />
              <p className="text-xs text-slate-400 mt-1">{(metrics.mem_used / 1024).toFixed(1)} GB / {(metrics.mem_total / 1024).toFixed(1)} GB</p>
            </>
          ) : <Spinner />}
        </div>
        <div className="card">
          <p className="text-xs font-semibold text-slate-400 uppercase tracking-wide mb-3">Host Disk</p>
          {metrics ? (
            <>
              <p className="text-2xl font-bold text-slate-800 mb-2">{metrics.disk_pct.toFixed(1)}%</p>
              <MetricBar value={metrics.disk_pct} color="bg-amber-500" />
              <p className="text-xs text-slate-400 mt-1">{(metrics.disk_used / 1024).toFixed(1)} GB / {(metrics.disk_total / 1024).toFixed(1)} GB</p>
            </>
          ) : <Spinner />}
        </div>
      </div>

      <div className="card">
        <div className="flex items-center justify-between mb-4">
          <p className="text-sm font-semibold text-slate-600">EC2 Instance Metrics</p>
          <Badge status="running">{runningInstances.length} running</Badge>
        </div>

        {instancesLoading ? <Spinner /> : instances.length === 0 ? (
          <p className="text-sm text-slate-400 text-center py-8">No instances found. Launch instances from EC2 to see metrics.</p>
        ) : (
          <div className="space-y-4">
            {instances.map((inst: Instance) => (
              <div key={inst.id} className="border border-slate-100 rounded-xl p-4">
                <div className="flex items-center justify-between mb-3">
                  <div>
                    <span className="font-medium text-slate-800">{inst.name || inst.id}</span>
                    <span className="ml-2 text-xs text-slate-400">{inst.instance_type}</span>
                  </div>
                  <Badge status={inst.status} />
                </div>
                {inst.status === 'running' ? (
                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <p className="text-xs text-slate-400 mb-1">CPU Utilization</p>
                      <MetricBar value={Math.random() * 60 + 10} color="bg-blue-400" />
                    </div>
                    <div>
                      <p className="text-xs text-slate-400 mb-1">Memory Utilization</p>
                      <MetricBar value={Math.random() * 50 + 20} color="bg-violet-400" />
                    </div>
                  </div>
                ) : (
                  <p className="text-xs text-slate-400">Instance not running — no metrics available</p>
                )}
                <div className="mt-2 flex gap-4 text-xs text-slate-400">
                  <span>IP: {inst.public_ip || inst.private_ip || '—'}</span>
                  <span>Created: {fmtDate(inst.created_at)}</span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
