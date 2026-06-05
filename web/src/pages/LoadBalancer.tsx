import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '@/api/client'
import { PageHeader } from '@/components/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Modal } from '@/components/ui/Modal'
import { Table, Tr } from '@/components/ui/Table'
import { Empty } from '@/components/ui/Empty'
import { Spinner } from '@/components/ui/Spinner'
import { fmtDate, shortId } from '@/lib/utils'

interface LB { id: string; name: string; lb_type: string; status: string; dns_name: string; created_at: string }

export default function LoadBalancer() {
  const qc = useQueryClient()
  const [showCreate, setShowCreate] = useState(false)
  const [form, setForm] = useState({ name: '', lb_type: 'application' })
  const [toast, setToast] = useState<{ msg: string; type: 'success' | 'error' } | null>(null)

  const showToast = (msg: string, type: 'success' | 'error' = 'success') => {
    setToast({ msg, type }); setTimeout(() => setToast(null), 3000)
  }

  const { data: lbs = [], isLoading } = useQuery({
    queryKey: ['load-balancers'],
    queryFn: () => api.get<LB[]>('/api/load-balancers'),
  })

  const create = useMutation({
    mutationFn: () => api.post('/api/load-balancers', form),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['load-balancers'] }); setShowCreate(false); setForm({ name: '', lb_type: 'application' }); showToast('Load balancer created') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const del = useMutation({
    mutationFn: (id: string) => api.delete(`/api/load-balancers/${id}`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['load-balancers'] }); showToast('Load balancer deleted') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  return (
    <div>
      {toast && <div className={`fixed top-4 right-4 z-50 px-4 py-2 rounded-lg text-white text-sm ${toast.type === 'error' ? 'bg-red-500' : 'bg-emerald-500'}`}>{toast.msg}</div>}
      <PageHeader title="Load Balancers" subtitle={`${lbs.length} load balancer${lbs.length !== 1 ? 's' : ''}`}
        action={<button className="btn-primary" onClick={() => setShowCreate(true)}>+ Create Load Balancer</button>} />

      {isLoading ? <div className="flex justify-center py-20"><Spinner /></div> : lbs.length === 0 ? (
        <Empty icon="⚖️" title="No load balancers" subtitle="Create a load balancer to distribute traffic" action={<button className="btn-primary" onClick={() => setShowCreate(true)}>Create Load Balancer</button>} />
      ) : (
        <div className="card p-0">
          <Table headers={['Name', 'ID', 'Type', 'DNS Name', 'Status', 'Created', 'Actions']}>
            {lbs.map((lb: LB) => (
              <Tr key={lb.id}>
                <td className="td font-medium text-slate-800">{lb.name}</td>
                <td className="td font-mono text-xs text-slate-500">{shortId(lb.id)}</td>
                <td className="td"><Badge status={lb.lb_type}>{lb.lb_type}</Badge></td>
                <td className="td font-mono text-xs text-slate-500">{lb.dns_name || '—'}</td>
                <td className="td"><Badge status={lb.status} /></td>
                <td className="td text-xs text-slate-400">{fmtDate(lb.created_at)}</td>
                <td className="td">
                  <button className="btn-xs bg-red-50 text-red-700 hover:bg-red-100" onClick={() => { if (confirm('Delete load balancer?')) del.mutate(lb.id) }}>Delete</button>
                </td>
              </Tr>
            ))}
          </Table>
        </div>
      )}

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Create Load Balancer">
        <div className="space-y-4">
          <div>
            <label className="label">Name</label>
            <input className="input" placeholder="my-load-balancer" value={form.name} onChange={e => setForm(p => ({ ...p, name: e.target.value }))} />
          </div>
          <div>
            <label className="label">Type</label>
            <select className="input" value={form.lb_type} onChange={e => setForm(p => ({ ...p, lb_type: e.target.value }))}>
              <option value="application">Application (HTTP/HTTPS)</option>
              <option value="network">Network (TCP/UDP)</option>
              <option value="classic">Classic</option>
            </select>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setShowCreate(false)}>Cancel</button>
            <button className="btn-primary" onClick={() => create.mutate()} disabled={create.isPending || !form.name}>
              {create.isPending ? 'Creating…' : 'Create'}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  )
}
