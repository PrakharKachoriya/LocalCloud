import { useQuery } from '@tanstack/react-query'
import { cost } from '@/api/client'
import type { CostData } from '@/api/client'
import { PageHeader } from '@/components/PageHeader'
import { Spinner } from '@/components/ui/Spinner'
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, Cell } from 'recharts'

export default function Cost() {
  const { data, isLoading } = useQuery({ queryKey: ['cost'], queryFn: cost.breakdown })

  if (isLoading) return <div className="flex justify-center py-20"><Spinner /></div>
  if (!data) return null

  const { grand_total, monthly_estimate, breakdown } = data as CostData

  const chartData = Object.entries(breakdown).map(([service, info]) => ({
    service: service.replace('_', ' ').replace(/\b\w/g, l => l.toUpperCase()),
    cost: info.total,
    color: info.color || '#6366f1',
  })).sort((a, b) => b.cost - a.cost)

  return (
    <div>
      <PageHeader title="Cost Explorer" subtitle="Resource usage and billing" />

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
        <div className="card">
          <p className="text-xs font-semibold text-slate-400 uppercase tracking-wide mb-1">Total Cost (Simulated)</p>
          <p className="text-3xl font-bold text-slate-800">${grand_total.toFixed(2)}</p>
          <p className="text-xs text-slate-400 mt-1">all time</p>
        </div>
        <div className="card">
          <p className="text-xs font-semibold text-slate-400 uppercase tracking-wide mb-1">Monthly Estimate</p>
          <p className="text-3xl font-bold text-blue-600">${monthly_estimate.toFixed(2)}</p>
          <p className="text-xs text-slate-400 mt-1">projected this month</p>
        </div>
        <div className="card">
          <p className="text-xs font-semibold text-slate-400 uppercase tracking-wide mb-1">Services</p>
          <p className="text-3xl font-bold text-slate-800">{Object.keys(breakdown).length}</p>
          <p className="text-xs text-slate-400 mt-1">generating cost</p>
        </div>
      </div>

      <div className="card mb-6">
        <p className="text-sm font-semibold text-slate-600 mb-4">Cost by Service</p>
        {chartData.length > 0 ? (
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={chartData} margin={{ top: 5, right: 20, left: 10, bottom: 60 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" vertical={false} />
              <XAxis dataKey="service" tick={{ fontSize: 11, fill: '#94a3b8' }} angle={-35} textAnchor="end" interval={0} />
              <YAxis tickFormatter={v => `$${v}`} tick={{ fontSize: 11, fill: '#94a3b8' }} width={50} />
              <Tooltip formatter={(v: number) => [`$${v.toFixed(4)}`, 'Cost']} contentStyle={{ fontSize: 12, borderRadius: 8 }} />
              <Bar dataKey="cost" radius={[4, 4, 0, 0]}>
                {chartData.map((entry, index) => (
                  <Cell key={index} fill={entry.color} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        ) : (
          <p className="text-slate-400 text-center py-8 text-sm">No cost data available yet</p>
        )}
      </div>

      <div className="card p-0">
        <div className="px-6 py-4 border-b border-slate-100">
          <h2 className="font-semibold text-slate-700">Cost Breakdown</h2>
        </div>
        <table className="w-full">
          <thead className="bg-slate-50 border-b border-slate-100">
            <tr>
              <th className="th">Service</th>
              <th className="th text-right">Resources</th>
              <th className="th text-right">Total Cost</th>
              <th className="th text-right">% of Total</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(breakdown).length === 0 ? (
              <tr><td colSpan={4} className="td text-center text-slate-400 py-8">No cost data — start using services</td></tr>
            ) : Object.entries(breakdown).sort(([, a], [, b]) => b.total - a.total).map(([service, info]) => (
              <tr key={service} className="border-t border-slate-100 hover:bg-slate-50/70">
                <td className="td">
                  <div className="flex items-center gap-2">
                    <div className="w-3 h-3 rounded-full" style={{ backgroundColor: info.color || '#6366f1' }} />
                    <span className="font-medium text-slate-800 capitalize">{service.replace('_', ' ')}</span>
                  </div>
                </td>
                <td className="td text-right text-sm text-slate-500">{info.resources?.length ?? 0}</td>
                <td className="td text-right font-mono text-sm font-semibold text-slate-800">${info.total.toFixed(4)}</td>
                <td className="td text-right text-sm text-slate-500">
                  {grand_total > 0 ? ((info.total / grand_total) * 100).toFixed(1) : '0.0'}%
                </td>
              </tr>
            ))}
          </tbody>
          <tfoot className="border-t-2 border-slate-200 bg-slate-50">
            <tr>
              <td className="td font-bold text-slate-800">Total</td>
              <td className="td" />
              <td className="td text-right font-mono font-bold text-slate-800">${grand_total.toFixed(4)}</td>
              <td className="td text-right font-bold text-slate-800">100%</td>
            </tr>
          </tfoot>
        </table>
      </div>
    </div>
  )
}
