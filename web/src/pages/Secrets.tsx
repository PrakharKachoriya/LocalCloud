import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '@/api/client'
import { PageHeader } from '@/components/PageHeader'
import { Modal } from '@/components/ui/Modal'
import { Table, Tr } from '@/components/ui/Table'
import { Empty } from '@/components/ui/Empty'
import { Spinner } from '@/components/ui/Spinner'
import { fmtDate } from '@/lib/utils'

interface Secret { id: string; name: string; description: string; created_at: string; last_rotated_at: string }
interface SecretValue { secret_value: string }

export default function Secrets() {
  const qc = useQueryClient()
  const [showCreate, setShowCreate] = useState(false)
  const [form, setForm] = useState({ name: '', secret_value: '', description: '' })
  const [revealedSecrets, setRevealedSecrets] = useState<Record<string, string>>({})
  const [loadingReveal, setLoadingReveal] = useState<string | null>(null)
  const [toast, setToast] = useState<{ msg: string; type: 'success' | 'error' } | null>(null)

  const showToast = (msg: string, type: 'success' | 'error' = 'success') => {
    setToast({ msg, type }); setTimeout(() => setToast(null), 3000)
  }

  const { data: secrets = [], isLoading } = useQuery({ queryKey: ['secrets'], queryFn: () => api.get<Secret[]>('/api/secrets') })

  const create = useMutation({
    mutationFn: () => api.post('/api/secrets', form),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['secrets'] }); setShowCreate(false); setForm({ name: '', secret_value: '', description: '' }); showToast('Secret created') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const del = useMutation({
    mutationFn: (id: string) => api.delete(`/api/secrets/${id}`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['secrets'] }); showToast('Secret deleted') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  async function handleReveal(s: Secret) {
    if (revealedSecrets[s.id]) {
      setRevealedSecrets(prev => { const n = { ...prev }; delete n[s.id]; return n })
      return
    }
    setLoadingReveal(s.id)
    try {
      const data = await api.get<SecretValue>(`/api/secrets/${s.id}/value`)
      setRevealedSecrets(prev => ({ ...prev, [s.id]: data.secret_value }))
    } catch (e: any) {
      showToast(e.message, 'error')
    } finally {
      setLoadingReveal(null)
    }
  }

  return (
    <div>
      {toast && <div className={`fixed top-4 right-4 z-50 px-4 py-2 rounded-lg text-white text-sm ${toast.type === 'error' ? 'bg-red-500' : 'bg-emerald-500'}`}>{toast.msg}</div>}
      <PageHeader title="Secrets Manager" subtitle={`${secrets.length} secret${secrets.length !== 1 ? 's' : ''}`}
        action={<button className="btn-primary" onClick={() => setShowCreate(true)}>+ Create Secret</button>} />

      {isLoading ? <div className="flex justify-center py-20"><Spinner /></div> : secrets.length === 0 ? (
        <Empty icon="🔐" title="No secrets" subtitle="Store sensitive data securely" action={<button className="btn-primary" onClick={() => setShowCreate(true)}>Create Secret</button>} />
      ) : (
        <div className="card p-0">
          <Table headers={['Name', 'Description', 'Value', 'Created', 'Actions']}>
            {secrets.map((s: Secret) => (
              <Tr key={s.id}>
                <td className="td font-medium text-slate-800">{s.name}</td>
                <td className="td text-sm text-slate-500">{s.description || '—'}</td>
                <td className="td">
                  {revealedSecrets[s.id] ? (
                    <code className="bg-slate-100 text-slate-700 px-2 py-1 rounded text-xs font-mono max-w-xs block truncate">{revealedSecrets[s.id]}</code>
                  ) : (
                    <code className="bg-slate-100 text-slate-400 px-2 py-1 rounded text-xs">••••••••</code>
                  )}
                </td>
                <td className="td text-xs text-slate-400">{fmtDate(s.created_at)}</td>
                <td className="td">
                  <div className="flex gap-1">
                    <button className="btn-xs bg-blue-50 text-blue-700 hover:bg-blue-100" onClick={() => handleReveal(s)} disabled={loadingReveal === s.id}>
                      {loadingReveal === s.id ? '…' : revealedSecrets[s.id] ? 'Hide' : 'Reveal'}
                    </button>
                    <button className="btn-xs bg-red-50 text-red-700 hover:bg-red-100" onClick={() => { if (confirm('Delete secret?')) del.mutate(s.id) }}>Delete</button>
                  </div>
                </td>
              </Tr>
            ))}
          </Table>
        </div>
      )}

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Create Secret">
        <div className="space-y-4">
          <div>
            <label className="label">Secret Name</label>
            <input className="input" placeholder="my-secret or /app/prod/db-password" value={form.name} onChange={e => setForm(p => ({ ...p, name: e.target.value }))} />
          </div>
          <div>
            <label className="label">Secret Value</label>
            <textarea className="input font-mono text-sm" rows={4} placeholder='{"username":"admin","password":"secret"}' value={form.secret_value} onChange={e => setForm(p => ({ ...p, secret_value: e.target.value }))} />
          </div>
          <div>
            <label className="label">Description (optional)</label>
            <input className="input" placeholder="Database credentials for production" value={form.description} onChange={e => setForm(p => ({ ...p, description: e.target.value }))} />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setShowCreate(false)}>Cancel</button>
            <button className="btn-primary" onClick={() => create.mutate()} disabled={create.isPending || !form.name || !form.secret_value}>
              {create.isPending ? 'Creating…' : 'Create Secret'}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  )
}
