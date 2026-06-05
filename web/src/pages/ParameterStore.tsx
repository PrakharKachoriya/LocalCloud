import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { paramStore } from '@/api/client'
import type { SSMParam } from '@/api/client'
import { PageHeader } from '@/components/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Modal } from '@/components/ui/Modal'
import { Table, Tr } from '@/components/ui/Table'
import { Empty } from '@/components/ui/Empty'
import { Spinner } from '@/components/ui/Spinner'
import { fmtDate } from '@/lib/utils'

export default function ParameterStore() {
  const qc = useQueryClient()
  const [showCreate, setShowCreate] = useState(false)
  const [form, setForm] = useState({ name: '', param_type: 'String', value: '' })
  const [revealedParams, setRevealedParams] = useState<Record<string, string>>({})
  const [loadingReveal, setLoadingReveal] = useState<string | null>(null)
  const [toast, setToast] = useState<{ msg: string; type: 'success' | 'error' } | null>(null)

  const showToast = (msg: string, type: 'success' | 'error' = 'success') => {
    setToast({ msg, type }); setTimeout(() => setToast(null), 3000)
  }

  const { data: params = [], isLoading } = useQuery({ queryKey: ['parameters'], queryFn: paramStore.list })

  const create = useMutation({
    mutationFn: () => paramStore.put(form),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['parameters'] }); setShowCreate(false); setForm({ name: '', param_type: 'String', value: '' }); showToast('Parameter created') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const del = useMutation({
    mutationFn: (name: string) => paramStore.del(name),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['parameters'] }); showToast('Parameter deleted') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  async function handleReveal(p: SSMParam) {
    if (revealedParams[p.name]) {
      setRevealedParams(prev => { const n = { ...prev }; delete n[p.name]; return n })
      return
    }
    setLoadingReveal(p.name)
    try {
      const data = await paramStore.get(p.name)
      setRevealedParams(prev => ({ ...prev, [p.name]: data.value }))
    } catch (e: any) {
      showToast(e.message, 'error')
    } finally {
      setLoadingReveal(null)
    }
  }

  // Group by path prefix
  const grouped = params.reduce((acc: Record<string, SSMParam[]>, p: SSMParam) => {
    const parts = p.name.split('/')
    const prefix = parts.length > 2 ? `/${parts[1]}` : '/'
    if (!acc[prefix]) acc[prefix] = []
    acc[prefix].push(p)
    return acc
  }, {})

  return (
    <div>
      {toast && <div className={`fixed top-4 right-4 z-50 px-4 py-2 rounded-lg text-white text-sm ${toast.type === 'error' ? 'bg-red-500' : 'bg-emerald-500'}`}>{toast.msg}</div>}
      <PageHeader title="Parameter Store" subtitle={`${params.length} parameter${params.length !== 1 ? 's' : ''}`}
        action={<button className="btn-primary" onClick={() => setShowCreate(true)}>+ Create Parameter</button>} />

      {isLoading ? <div className="flex justify-center py-20"><Spinner /></div> : params.length === 0 ? (
        <Empty icon="⚙️" title="No parameters" subtitle="Store configuration as key-value pairs" action={<button className="btn-primary" onClick={() => setShowCreate(true)}>Create Parameter</button>} />
      ) : (
        <div className="space-y-4">
          {Object.entries(grouped).map(([prefix, items]) => (
            <div key={prefix}>
              <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wide mb-2 px-1">{prefix}</h3>
              <div className="card p-0">
                <Table headers={['Name', 'Type', 'Version', 'Value', 'Updated', 'Actions']}>
                  {(items as SSMParam[]).map(p => (
                    <Tr key={p.id}>
                      <td className="td font-mono text-sm text-slate-700">{p.name}</td>
                      <td className="td"><Badge status={p.param_type === 'SecureString' ? 'pending' : 'active'}>{p.param_type}</Badge></td>
                      <td className="td text-sm text-slate-500">v{p.version}</td>
                      <td className="td">
                        {p.param_type === 'SecureString' ? (
                          revealedParams[p.name] ? (
                            <code className="bg-slate-100 text-slate-700 px-2 py-1 rounded text-xs font-mono max-w-xs block truncate">{revealedParams[p.name]}</code>
                          ) : (
                            <code className="bg-slate-100 text-slate-400 px-2 py-1 rounded text-xs">••••••••</code>
                          )
                        ) : (
                          <code className="bg-slate-100 text-slate-700 px-2 py-1 rounded text-xs font-mono max-w-xs block truncate">{p.value}</code>
                        )}
                      </td>
                      <td className="td text-xs text-slate-400">{fmtDate(p.updated_at)}</td>
                      <td className="td">
                        <div className="flex gap-1">
                          {p.param_type === 'SecureString' && (
                            <button className="btn-xs bg-blue-50 text-blue-700 hover:bg-blue-100" onClick={() => handleReveal(p)} disabled={loadingReveal === p.name}>
                              {loadingReveal === p.name ? '…' : revealedParams[p.name] ? 'Hide' : 'Reveal'}
                            </button>
                          )}
                          <button className="btn-xs bg-red-50 text-red-700 hover:bg-red-100" onClick={() => { if (confirm('Delete parameter?')) del.mutate(p.name) }}>Delete</button>
                        </div>
                      </td>
                    </Tr>
                  ))}
                </Table>
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Create Parameter">
        <div className="space-y-4">
          <div>
            <label className="label">Name</label>
            <input className="input font-mono" placeholder="/app/prod/database-url" value={form.name} onChange={e => setForm(p => ({ ...p, name: e.target.value }))} />
            <p className="text-xs text-slate-400 mt-1">Use hierarchical paths like /app/env/key</p>
          </div>
          <div>
            <label className="label">Type</label>
            <select className="input" value={form.param_type} onChange={e => setForm(p => ({ ...p, param_type: e.target.value }))}>
              <option value="String">String</option>
              <option value="SecureString">SecureString (encrypted)</option>
              <option value="StringList">StringList</option>
            </select>
          </div>
          <div>
            <label className="label">Value</label>
            <textarea className="input font-mono text-sm" rows={3} placeholder="parameter value" value={form.value} onChange={e => setForm(p => ({ ...p, value: e.target.value }))} />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setShowCreate(false)}>Cancel</button>
            <button className="btn-primary" onClick={() => create.mutate()} disabled={create.isPending || !form.name || !form.value}>
              {create.isPending ? 'Creating…' : 'Create'}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  )
}
