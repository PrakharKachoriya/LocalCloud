import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { storage } from '@/api/client'
import type { Bucket } from '@/api/client'
import { PageHeader } from '@/components/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Modal } from '@/components/ui/Modal'
import { Table, Tr } from '@/components/ui/Table'
import { Empty } from '@/components/ui/Empty'
import { Spinner } from '@/components/ui/Spinner'
import { fmtDate } from '@/lib/utils'

export default function Storage() {
  const qc = useQueryClient()
  const [showCreate, setShowCreate] = useState(false)
  const [form, setForm] = useState({ name: '', region: 'us-east-1', is_public: false })
  const [toast, setToast] = useState<{ msg: string; type: 'success' | 'error' } | null>(null)

  const showToast = (msg: string, type: 'success' | 'error' = 'success') => {
    setToast({ msg, type }); setTimeout(() => setToast(null), 3000)
  }

  const { data: buckets = [], isLoading } = useQuery({ queryKey: ['buckets'], queryFn: storage.list })

  const create = useMutation({
    mutationFn: () => storage.create(form),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['buckets'] }); setShowCreate(false); setForm({ name: '', region: 'us-east-1', is_public: false }); showToast('Bucket created') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const del = useMutation({
    mutationFn: (id: string) => storage.del(id),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['buckets'] }); showToast('Bucket deleted') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  return (
    <div>
      {toast && <div className={`fixed top-4 right-4 z-50 px-4 py-2 rounded-lg text-white text-sm ${toast.type === 'error' ? 'bg-red-500' : 'bg-emerald-500'}`}>{toast.msg}</div>}
      <PageHeader title="S3 Buckets" subtitle={`${buckets.length} bucket${buckets.length !== 1 ? 's' : ''}`}
        action={<button className="btn-primary" onClick={() => setShowCreate(true)}>+ Create Bucket</button>} />

      {isLoading ? <div className="flex justify-center py-20"><Spinner /></div> : buckets.length === 0 ? (
        <Empty icon="🪣" title="No buckets" subtitle="Create your first S3 bucket" action={<button className="btn-primary" onClick={() => setShowCreate(true)}>Create Bucket</button>} />
      ) : (
        <div className="card p-0">
          <Table headers={['Name', 'Region', 'Access', 'Created', 'Actions']}>
            {buckets.map((b: Bucket) => (
              <Tr key={b.id}>
                <td className="td font-medium text-slate-800">{b.name}</td>
                <td className="td text-sm text-slate-500">{b.region}</td>
                <td className="td"><Badge status={b.is_public ? 'running' : 'stopped'}>{b.is_public ? 'Public' : 'Private'}</Badge></td>
                <td className="td text-xs text-slate-400">{fmtDate(b.created_at)}</td>
                <td className="td">
                  <button className="btn-xs bg-red-50 text-red-700 hover:bg-red-100" onClick={() => { if (confirm(`Delete bucket "${b.name}"?`)) del.mutate(b.id) }}>Delete</button>
                </td>
              </Tr>
            ))}
          </Table>
        </div>
      )}

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Create Bucket">
        <div className="space-y-4">
          <div>
            <label className="label">Bucket Name</label>
            <input className="input" placeholder="my-bucket" value={form.name} onChange={e => setForm(p => ({ ...p, name: e.target.value }))} />
            <p className="text-xs text-slate-400 mt-1">Lowercase letters, numbers, hyphens only</p>
          </div>
          <div>
            <label className="label">Region</label>
            <select className="input" value={form.region} onChange={e => setForm(p => ({ ...p, region: e.target.value }))}>
              <option>us-east-1</option>
              <option>us-west-2</option>
              <option>eu-west-1</option>
              <option>ap-southeast-1</option>
            </select>
          </div>
          <div className="flex items-center gap-2">
            <input type="checkbox" id="is_public" checked={form.is_public} onChange={e => setForm(p => ({ ...p, is_public: e.target.checked }))} className="rounded" />
            <label htmlFor="is_public" className="text-sm text-slate-700">Public bucket</label>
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
