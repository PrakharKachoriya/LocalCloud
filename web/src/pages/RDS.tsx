import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '@/api/client'
import type { RDS as RDSType } from '@/api/client'
import { PageHeader } from '@/components/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Modal } from '@/components/ui/Modal'
import { Table, Tr } from '@/components/ui/Table'
import { Empty } from '@/components/ui/Empty'
import { Spinner } from '@/components/ui/Spinner'
import { shortId } from '@/lib/utils'

const ENGINES = ['mysql', 'postgres', 'mariadb', 'sqlite']
const CLASSES = ['db.t3.micro', 'db.t3.small', 'db.t3.medium', 'db.m5.large', 'db.m5.xlarge']

export default function RDS() {
  const qc = useQueryClient()
  const [showCreate, setShowCreate] = useState(false)
  const [form, setForm] = useState({ name: '', engine: 'postgres', instance_class: 'db.t3.micro', username: 'admin', password: '' })
  const [toast, setToast] = useState<{ msg: string; type: 'success' | 'error' } | null>(null)

  const showToast = (msg: string, type: 'success' | 'error' = 'success') => {
    setToast({ msg, type }); setTimeout(() => setToast(null), 3000)
  }

  const { data: instances = [], isLoading } = useQuery({ queryKey: ['rds-instances'], queryFn: () => api.get<RDSType[]>('/api/rds/instances') })

  const create = useMutation({
    mutationFn: () => api.post('/api/rds/instances', form),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['rds-instances'] }); setShowCreate(false); setForm({ name: '', engine: 'postgres', instance_class: 'db.t3.micro', username: 'admin', password: '' }); showToast('RDS instance created') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const del = useMutation({
    mutationFn: (id: string) => api.delete(`/api/rds/instances/${id}`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['rds-instances'] }); showToast('Instance deleted') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const engineIcons: Record<string, string> = { mysql: '🐬', postgres: '🐘', mariadb: '🦭', sqlite: '🗃️', redis: '🔴' }

  return (
    <div>
      {toast && <div className={`fixed top-4 right-4 z-50 px-4 py-2 rounded-lg text-white text-sm ${toast.type === 'error' ? 'bg-red-500' : 'bg-emerald-500'}`}>{toast.msg}</div>}
      <PageHeader title="RDS Instances" subtitle={`${instances.length} database${instances.length !== 1 ? 's' : ''}`}
        action={<button className="btn-primary" onClick={() => setShowCreate(true)}>+ Create Instance</button>} />

      {isLoading ? <div className="flex justify-center py-20"><Spinner /></div> : instances.length === 0 ? (
        <Empty icon="🗄️" title="No RDS instances" subtitle="Create your first database instance" action={<button className="btn-primary" onClick={() => setShowCreate(true)}>Create Instance</button>} />
      ) : (
        <div className="card p-0">
          <Table headers={['Name', 'ID', 'Engine', 'Class', 'Status', 'Endpoint', 'Actions']}>
            {instances.map((db: RDSType) => (
              <Tr key={db.id}>
                <td className="td font-medium text-slate-800">{db.name}</td>
                <td className="td font-mono text-xs text-slate-500">{shortId(db.id)}</td>
                <td className="td">
                  <span className="flex items-center gap-1">
                    <span>{engineIcons[db.engine] ?? '🗄️'}</span>
                    <span className="text-sm">{db.engine}</span>
                  </span>
                </td>
                <td className="td text-sm text-slate-500">{db.instance_class}</td>
                <td className="td"><Badge status={db.status} /></td>
                <td className="td font-mono text-xs text-slate-400">{db.endpoint || '—'}</td>
                <td className="td">
                  <button className="btn-xs bg-red-50 text-red-700 hover:bg-red-100" onClick={() => { if (confirm('Delete RDS instance? This cannot be undone.')) del.mutate(db.id) }}>Delete</button>
                </td>
              </Tr>
            ))}
          </Table>
        </div>
      )}

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Create RDS Instance">
        <div className="space-y-4">
          <div>
            <label className="label">Instance Name</label>
            <input className="input" placeholder="my-database" value={form.name} onChange={e => setForm(p => ({ ...p, name: e.target.value }))} />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label">Engine</label>
              <select className="input" value={form.engine} onChange={e => setForm(p => ({ ...p, engine: e.target.value }))}>
                {ENGINES.map(e => <option key={e}>{e}</option>)}
              </select>
            </div>
            <div>
              <label className="label">Instance Class</label>
              <select className="input" value={form.instance_class} onChange={e => setForm(p => ({ ...p, instance_class: e.target.value }))}>
                {CLASSES.map(c => <option key={c}>{c}</option>)}
              </select>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label">Master Username</label>
              <input className="input" placeholder="admin" value={form.username} onChange={e => setForm(p => ({ ...p, username: e.target.value }))} />
            </div>
            <div>
              <label className="label">Master Password</label>
              <input type="password" className="input" placeholder="••••••••" value={form.password} onChange={e => setForm(p => ({ ...p, password: e.target.value }))} />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setShowCreate(false)}>Cancel</button>
            <button className="btn-primary" onClick={() => create.mutate()} disabled={create.isPending || !form.name || !form.password}>
              {create.isPending ? 'Creating…' : 'Create Instance'}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  )
}
