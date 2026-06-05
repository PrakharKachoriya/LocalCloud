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

interface ASG {
  id: string
  name: string
  min_size: number
  max_size: number
  desired_capacity: number
  current_size: number
  status: string
  launch_template: string
  created_at: string
}

const INSTANCE_TYPES = ['t2.micro', 't2.small', 't2.medium', 't3.micro', 't3.small', 'm5.large']

export default function AutoScaling() {
  const qc = useQueryClient()
  const [showCreate, setShowCreate] = useState(false)
  const [form, setForm] = useState({ name: '', min_size: 1, max_size: 3, desired_capacity: 1, launch_template: 't2.micro' })
  const [toast, setToast] = useState<{ msg: string; type: 'success' | 'error' } | null>(null)

  const showToast = (msg: string, type: 'success' | 'error' = 'success') => {
    setToast({ msg, type }); setTimeout(() => setToast(null), 3000)
  }

  const { data: asgs = [], isLoading } = useQuery({
    queryKey: ['asgs'],
    queryFn: () => api.get<ASG[]>('/api/autoscaling/groups'),
  })

  const create = useMutation({
    mutationFn: () => api.post('/api/autoscaling/groups', form),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['asgs'] }); setShowCreate(false); setForm({ name: '', min_size: 1, max_size: 3, desired_capacity: 1, launch_template: 't2.micro' }); showToast('Auto Scaling Group created') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const del = useMutation({
    mutationFn: (id: string) => api.delete(`/api/autoscaling/groups/${id}`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['asgs'] }); showToast('ASG deleted') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const scale = useMutation({
    mutationFn: ({ id, desired }: { id: string; desired: number }) => api.put(`/api/autoscaling/groups/${id}`, { desired_capacity: desired }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['asgs'] }); showToast('Desired capacity updated') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  return (
    <div>
      {toast && <div className={`fixed top-4 right-4 z-50 px-4 py-2 rounded-lg text-white text-sm ${toast.type === 'error' ? 'bg-red-500' : 'bg-emerald-500'}`}>{toast.msg}</div>}
      <PageHeader title="Auto Scaling" subtitle={`${asgs.length} Auto Scaling Group${asgs.length !== 1 ? 's' : ''}`}
        action={<button className="btn-primary" onClick={() => setShowCreate(true)}>+ Create ASG</button>} />

      {isLoading ? <div className="flex justify-center py-20"><Spinner /></div> : asgs.length === 0 ? (
        <Empty icon="📈" title="No Auto Scaling Groups" subtitle="Create an ASG to automatically manage instance capacity" action={<button className="btn-primary" onClick={() => setShowCreate(true)}>Create ASG</button>} />
      ) : (
        <div className="card p-0">
          <Table headers={['Name', 'Min', 'Desired', 'Max', 'Current', 'Launch Template', 'Status', 'Created', 'Actions']}>
            {asgs.map((asg: ASG) => (
              <Tr key={asg.id}>
                <td className="td font-medium text-slate-800">{asg.name}</td>
                <td className="td text-sm text-slate-500">{asg.min_size}</td>
                <td className="td">
                  <div className="flex items-center gap-1">
                    <button className="w-5 h-5 text-xs bg-slate-100 rounded hover:bg-slate-200 flex items-center justify-center"
                      onClick={() => scale.mutate({ id: asg.id, desired: Math.max(asg.min_size, asg.desired_capacity - 1) })}>−</button>
                    <span className="text-sm font-semibold text-slate-700 w-4 text-center">{asg.desired_capacity}</span>
                    <button className="w-5 h-5 text-xs bg-slate-100 rounded hover:bg-slate-200 flex items-center justify-center"
                      onClick={() => scale.mutate({ id: asg.id, desired: Math.min(asg.max_size, asg.desired_capacity + 1) })}>+</button>
                  </div>
                </td>
                <td className="td text-sm text-slate-500">{asg.max_size}</td>
                <td className="td text-sm font-semibold">{asg.current_size ?? asg.desired_capacity}</td>
                <td className="td text-sm text-slate-500">{asg.launch_template}</td>
                <td className="td"><Badge status={asg.status} /></td>
                <td className="td text-xs text-slate-400">{fmtDate(asg.created_at)}</td>
                <td className="td">
                  <button className="btn-xs bg-red-50 text-red-700 hover:bg-red-100" onClick={() => { if (confirm('Delete ASG?')) del.mutate(asg.id) }}>Delete</button>
                </td>
              </Tr>
            ))}
          </Table>
        </div>
      )}

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Create Auto Scaling Group">
        <div className="space-y-4">
          <div>
            <label className="label">Name</label>
            <input className="input" placeholder="my-asg" value={form.name} onChange={e => setForm(p => ({ ...p, name: e.target.value }))} />
          </div>
          <div>
            <label className="label">Launch Template (Instance Type)</label>
            <select className="input" value={form.launch_template} onChange={e => setForm(p => ({ ...p, launch_template: e.target.value }))}>
              {INSTANCE_TYPES.map(t => <option key={t}>{t}</option>)}
            </select>
          </div>
          <div className="grid grid-cols-3 gap-4">
            <div>
              <label className="label">Min Size</label>
              <input type="number" className="input" min={0} value={form.min_size} onChange={e => setForm(p => ({ ...p, min_size: +e.target.value }))} />
            </div>
            <div>
              <label className="label">Desired</label>
              <input type="number" className="input" min={0} value={form.desired_capacity} onChange={e => setForm(p => ({ ...p, desired_capacity: +e.target.value }))} />
            </div>
            <div>
              <label className="label">Max Size</label>
              <input type="number" className="input" min={1} value={form.max_size} onChange={e => setForm(p => ({ ...p, max_size: +e.target.value }))} />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setShowCreate(false)}>Cancel</button>
            <button className="btn-primary" onClick={() => create.mutate()} disabled={create.isPending || !form.name}>
              {create.isPending ? 'Creating…' : 'Create ASG'}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  )
}
