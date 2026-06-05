import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { compute } from '@/api/client'
import type { Instance } from '@/api/client'
import { PageHeader } from '@/components/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Modal } from '@/components/ui/Modal'
import { Table, Tr } from '@/components/ui/Table'
import { Empty } from '@/components/ui/Empty'
import { Spinner } from '@/components/ui/Spinner'
import { fmtDate, shortId } from '@/lib/utils'

const INSTANCE_TYPES = ['t2.micro','t2.small','t2.medium','t3.micro','t3.small','t3.medium','m5.large','c5.large']
const IMAGES = ['ubuntu-22.04','ubuntu-20.04','amazon-linux-2','debian-11','centos-8']

export default function Compute() {
  const qc = useQueryClient()
  const [showCreate, setShowCreate] = useState(false)
  const [form, setForm] = useState({ name: '', instance_type: 't2.micro', image: 'ubuntu-22.04' })
  const [toast, setToast] = useState<{ msg: string; type: 'success' | 'error' } | null>(null)

  const showToast = (msg: string, type: 'success' | 'error' = 'success') => {
    setToast({ msg, type }); setTimeout(() => setToast(null), 3000)
  }

  const { data: instances = [], isLoading } = useQuery({ queryKey: ['instances'], queryFn: compute.list })

  const launch = useMutation({
    mutationFn: () => compute.launch(form),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['instances'] }); setShowCreate(false); setForm({ name: '', instance_type: 't2.micro', image: 'ubuntu-22.04' }); showToast('Instance launched') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const terminate = useMutation({
    mutationFn: (id: string) => compute.terminate(id),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['instances'] }); showToast('Instance terminated') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const start = useMutation({
    mutationFn: (id: string) => compute.start(id),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['instances'] }); showToast('Instance started') },
  })

  const stop = useMutation({
    mutationFn: (id: string) => compute.stop(id),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['instances'] }); showToast('Instance stopped') },
  })

  const inp = 'input'

  return (
    <div>
      {toast && <div className={`fixed top-4 right-4 z-50 px-4 py-2 rounded-lg text-white text-sm ${toast.type === 'error' ? 'bg-red-500' : 'bg-emerald-500'}`}>{toast.msg}</div>}
      <PageHeader title="EC2 Instances" subtitle={`${instances.length} instance${instances.length !== 1 ? 's' : ''}`}
        action={<button className="btn-primary" onClick={() => setShowCreate(true)}>+ Launch Instance</button>} />

      {isLoading ? <div className="flex justify-center py-20"><Spinner /></div> : instances.length === 0 ? (
        <Empty icon="🖥️" title="No instances" subtitle="Launch your first EC2 instance" action={<button className="btn-primary" onClick={() => setShowCreate(true)}>Launch Instance</button>} />
      ) : (
        <div className="card p-0">
          <Table headers={['Name', 'ID', 'Type', 'Image', 'Status', 'Public IP', 'Private IP', 'Created', 'Actions']}>
            {instances.map((i: Instance) => (
              <Tr key={i.id}>
                <td className="td font-medium text-slate-800">{i.name || '—'}</td>
                <td className="td font-mono text-xs text-slate-500">{shortId(i.id)}</td>
                <td className="td text-sm">{i.instance_type}</td>
                <td className="td text-sm text-slate-500">{i.image}</td>
                <td className="td"><Badge status={i.status} /></td>
                <td className="td font-mono text-xs">{i.public_ip || '—'}</td>
                <td className="td font-mono text-xs">{i.private_ip || '—'}</td>
                <td className="td text-xs text-slate-400">{fmtDate(i.created_at)}</td>
                <td className="td">
                  <div className="flex gap-1">
                    {i.status === 'stopped' && (
                      <button className="btn-xs bg-emerald-50 text-emerald-700 hover:bg-emerald-100" onClick={() => start.mutate(i.id)}>Start</button>
                    )}
                    {i.status === 'running' && (
                      <button className="btn-xs bg-amber-50 text-amber-700 hover:bg-amber-100" onClick={() => stop.mutate(i.id)}>Stop</button>
                    )}
                    <button className="btn-xs bg-red-50 text-red-700 hover:bg-red-100" onClick={() => { if (confirm('Terminate instance?')) terminate.mutate(i.id) }}>Terminate</button>
                  </div>
                </td>
              </Tr>
            ))}
          </Table>
        </div>
      )}

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Launch Instance">
        <div className="space-y-4">
          <div>
            <label className="label">Instance Name</label>
            <input className={inp} placeholder="my-server" value={form.name} onChange={e => setForm(p => ({ ...p, name: e.target.value }))} />
          </div>
          <div>
            <label className="label">Instance Type</label>
            <select className={inp} value={form.instance_type} onChange={e => setForm(p => ({ ...p, instance_type: e.target.value }))}>
              {INSTANCE_TYPES.map(t => <option key={t}>{t}</option>)}
            </select>
          </div>
          <div>
            <label className="label">Image</label>
            <select className={inp} value={form.image} onChange={e => setForm(p => ({ ...p, image: e.target.value }))}>
              {IMAGES.map(img => <option key={img}>{img}</option>)}
            </select>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setShowCreate(false)}>Cancel</button>
            <button className="btn-primary" onClick={() => launch.mutate()} disabled={launch.isPending || !form.name}>
              {launch.isPending ? 'Launching…' : 'Launch'}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  )
}
