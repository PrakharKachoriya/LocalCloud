import { useQuery } from '@tanstack/react-query'
import { dashboard } from '@/api/client'
import type { ActivityLog } from '@/api/client'
import { PageHeader } from '@/components/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Table, Tr } from '@/components/ui/Table'
import { Spinner } from '@/components/ui/Spinner'
import { fmtDate } from '@/lib/utils'

const SERVICE_COLORS: Record<string, string> = {
  ec2: 'bg-orange-100 text-orange-700',
  s3: 'bg-green-100 text-green-700',
  lambda: 'bg-yellow-100 text-yellow-700',
  sqs: 'bg-blue-100 text-blue-700',
  sns: 'bg-pink-100 text-pink-700',
  rds: 'bg-cyan-100 text-cyan-700',
  dynamodb: 'bg-violet-100 text-violet-700',
  iam: 'bg-red-100 text-red-700',
  ecs: 'bg-teal-100 text-teal-700',
  cloudformation: 'bg-indigo-100 text-indigo-700',
  stepfunctions: 'bg-purple-100 text-purple-700',
  apigateway: 'bg-emerald-100 text-emerald-700',
}

export default function Activity() {
  const { data: logs = [], isLoading, dataUpdatedAt } = useQuery({
    queryKey: ['activity'],
    queryFn: dashboard.activity,
    refetchInterval: 10000,
  })

  const lastUpdated = dataUpdatedAt ? new Date(dataUpdatedAt).toLocaleTimeString() : '—'

  return (
    <div>
      <PageHeader title="Activity Log" subtitle={`Auto-refreshes every 10s · Last updated: ${lastUpdated}`} />

      {isLoading ? (
        <div className="flex justify-center py-20"><Spinner /></div>
      ) : logs.length === 0 ? (
        <div className="card text-center py-16">
          <div className="text-5xl mb-4 opacity-30">📋</div>
          <p className="font-semibold text-slate-600">No activity yet</p>
          <p className="text-sm text-slate-400 mt-1">Actions on services will appear here</p>
        </div>
      ) : (
        <div className="card p-0">
          <Table headers={['Service', 'Action', 'Resource', 'Status', 'Message', 'Timestamp']}>
            {logs.map((log: ActivityLog) => (
              <Tr key={log.id}>
                <td className="td">
                  <span className={`badge text-xs font-semibold uppercase tracking-wide ${SERVICE_COLORS[log.service.toLowerCase()] ?? 'bg-slate-100 text-slate-600'}`}>
                    {log.service}
                  </span>
                </td>
                <td className="td font-medium text-slate-800">{log.action}</td>
                <td className="td font-mono text-sm text-slate-600 max-w-[200px] truncate">{log.resource_name || '—'}</td>
                <td className="td"><Badge status={log.status} /></td>
                <td className="td text-sm text-slate-400 max-w-[250px] truncate" title={log.message}>{log.message || '—'}</td>
                <td className="td text-xs text-slate-400 whitespace-nowrap">{fmtDate(log.created_at)}</td>
              </Tr>
            ))}
          </Table>
        </div>
      )}

      <p className="text-xs text-slate-400 text-center mt-4">
        Showing {logs.length} recent event{logs.length !== 1 ? 's' : ''}
      </p>
    </div>
  )
}
