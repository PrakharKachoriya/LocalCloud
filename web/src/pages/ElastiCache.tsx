import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { elasticache } from '@/api/client'
import type { CacheCluster } from '@/api/client'
import { PageHeader } from '@/components/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Modal } from '@/components/ui/Modal'
import { Table, Tr } from '@/components/ui/Table'
import { Empty } from '@/components/ui/Empty'
import { Spinner } from '@/components/ui/Spinner'
import { shortId } from '@/lib/utils'

const NODE_TYPES = ['cache.t3.micro', 'cache.t3.small', 'cache.t3.medium', 'cache.m5.large', 'cache.r5.large']

export default function ElastiCache() {
  const qc = useQueryClient()
  const [showCreate, setShowCreate] = useState(false)
  const [form, setForm] = useState({ name: '', engine: 'redis', node_type: 'cache.t3.micro' })
  const [toast, setToast] = useState<{ msg: string; type: 'success' | 'error' } | null>(null)

  const showToast = (msg: string, type: 'success' | 'error' = 'success') => {
    setToast({ msg, type }); setTimeout(() => setToast(null), 3000)
  }

  const { data: clusters = [], isLoading } = useQuery({ queryKey: ['cache-clusters'], queryFn: elasticache.list })

  const create = useMutation({
    mutationFn: () => elasticache.create(form),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['cache-clusters'] }); setShowCreate(false); setForm({ name: '', engine: 'redis', node_type: 'cache.t3.micro' }); showToast('Cache cluster created') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const del = useMutation({
    mutationFn: (id: string) => elasticache.del(id),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['cache-clusters'] }); showToast('Cluster deleted') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  return (
    <div>
      {toast && <div className={`fixed top-4 right-4 z-50 px-4 py-2 rounded-lg text-white text-sm ${toast.type === 'error' ? 'bg-red-500' : 'bg-emerald-500'}`}>{toast.msg}</div>}
      <PageHeader title="ElastiCache" subtitle={`${clusters.length} cluster${clusters.length !== 1 ? 's' : ''}`}
        action={<button className="btn-primary" onClick={() => setShowCreate(true)}>+ Create Cluster</button>} />

      {isLoading ? <div className="flex justify-center py-20"><Spinner /></div> : clusters.length === 0 ? (
        <Empty icon="⚡" title="No cache clusters" subtitle="Create a Redis or Memcached cluster" action={<button className="btn-primary" onClick={() => setShowCreate(true)}>Create Cluster</button>} />
      ) : (
        <div className="card p-0">
          <Table headers={['Name', 'ID', 'Engine', 'Node Type', 'Status', 'Endpoint', 'Actions']}>
            {clusters.map((c: CacheCluster) => (
              <Tr key={c.id}>
                <td className="td font-medium text-slate-800">{c.name}</td>
                <td className="td font-mono text-xs text-slate-500">{shortId(c.id)}</td>
                <td className="td">
                  <Badge status={c.engine === 'redis' ? 'running' : 'active'}>{c.engine}</Badge>
                </td>
                <td className="td text-sm text-slate-500">{c.node_type}</td>
                <td className="td"><Badge status={c.status} /></td>
                <td className="td font-mono text-xs text-slate-400">{c.endpoint || '—'}</td>
                <td className="td">
                  <button className="btn-xs bg-red-50 text-red-700 hover:bg-red-100" onClick={() => { if (confirm('Delete cluster?')) del.mutate(c.id) }}>Delete</button>
                </td>
              </Tr>
            ))}
          </Table>
        </div>
      )}

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Create Cache Cluster">
        <div className="space-y-4">
          <div>
            <label className="label">Cluster Name</label>
            <input className="input" placeholder="my-cache" value={form.name} onChange={e => setForm(p => ({ ...p, name: e.target.value }))} />
          </div>
          <div>
            <label className="label">Engine</label>
            <select className="input" value={form.engine} onChange={e => setForm(p => ({ ...p, engine: e.target.value }))}>
              <option value="redis">Redis</option>
              <option value="memcached">Memcached</option>
            </select>
          </div>
          <div>
            <label className="label">Node Type</label>
            <select className="input" value={form.node_type} onChange={e => setForm(p => ({ ...p, node_type: e.target.value }))}>
              {NODE_TYPES.map(n => <option key={n}>{n}</option>)}
            </select>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setShowCreate(false)}>Cancel</button>
            <button className="btn-primary" onClick={() => create.mutate()} disabled={create.isPending || !form.name}>
              {create.isPending ? 'Creating…' : 'Create Cluster'}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  )
}
