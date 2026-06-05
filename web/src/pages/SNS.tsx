import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { snsApi } from '@/api/client'
import type { SNSTopic } from '@/api/client'
import { PageHeader } from '@/components/PageHeader'
import { Modal } from '@/components/ui/Modal'
import { Table, Tr } from '@/components/ui/Table'
import { Empty } from '@/components/ui/Empty'
import { Spinner } from '@/components/ui/Spinner'
import { fmtDate } from '@/lib/utils'

export default function SNS() {
  const qc = useQueryClient()
  const [showCreate, setShowCreate] = useState(false)
  const [subscribeTopic, setSubscribeTopic] = useState<SNSTopic | null>(null)
  const [publishTopic, setPublishTopic] = useState<SNSTopic | null>(null)
  const [form, setForm] = useState({ name: '', display_name: '' })
  const [subForm, setSubForm] = useState({ protocol: 'sqs', endpoint: '' })
  const [pubForm, setPubForm] = useState({ message: '', subject: '' })
  const [toast, setToast] = useState<{ msg: string; type: 'success' | 'error' } | null>(null)

  const showToast = (msg: string, type: 'success' | 'error' = 'success') => {
    setToast({ msg, type }); setTimeout(() => setToast(null), 3000)
  }

  const { data: topics = [], isLoading } = useQuery({ queryKey: ['sns-topics'], queryFn: snsApi.list })

  const create = useMutation({
    mutationFn: () => snsApi.create(form),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['sns-topics'] }); setShowCreate(false); setForm({ name: '', display_name: '' }); showToast('Topic created') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const del = useMutation({
    mutationFn: (id: string) => snsApi.del(id),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['sns-topics'] }); showToast('Topic deleted') },
  })

  const subscribe = useMutation({
    mutationFn: () => snsApi.subscribe(subscribeTopic!.id, subForm),
    onSuccess: () => { setSubscribeTopic(null); setSubForm({ protocol: 'sqs', endpoint: '' }); showToast('Subscription created') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const publish = useMutation({
    mutationFn: () => snsApi.publish(publishTopic!.id, pubForm),
    onSuccess: () => { setPublishTopic(null); setPubForm({ message: '', subject: '' }); showToast('Message published') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  return (
    <div>
      {toast && <div className={`fixed top-4 right-4 z-50 px-4 py-2 rounded-lg text-white text-sm ${toast.type === 'error' ? 'bg-red-500' : 'bg-emerald-500'}`}>{toast.msg}</div>}
      <PageHeader title="SNS Topics" subtitle={`${topics.length} topic${topics.length !== 1 ? 's' : ''}`}
        action={<button className="btn-primary" onClick={() => setShowCreate(true)}>+ Create Topic</button>} />

      {isLoading ? <div className="flex justify-center py-20"><Spinner /></div> : topics.length === 0 ? (
        <Empty icon="📢" title="No topics" subtitle="Create your first SNS topic" action={<button className="btn-primary" onClick={() => setShowCreate(true)}>Create Topic</button>} />
      ) : (
        <div className="card p-0">
          <Table headers={['Name', 'Display Name', 'ARN', 'Created', 'Actions']}>
            {topics.map((t: SNSTopic) => (
              <Tr key={t.id}>
                <td className="td font-medium text-slate-800">{t.name}</td>
                <td className="td text-sm text-slate-500">{t.display_name || '—'}</td>
                <td className="td font-mono text-xs text-slate-400">arn:lc:sns:local-1:000000:{t.name}</td>
                <td className="td text-xs text-slate-400">{fmtDate(t.created_at)}</td>
                <td className="td">
                  <div className="flex gap-1 flex-wrap">
                    <button className="btn-xs bg-blue-50 text-blue-700 hover:bg-blue-100" onClick={() => { setSubscribeTopic(t); setSubForm({ protocol: 'sqs', endpoint: '' }) }}>Subscribe</button>
                    <button className="btn-xs bg-violet-50 text-violet-700 hover:bg-violet-100" onClick={() => { setPublishTopic(t); setPubForm({ message: '', subject: '' }) }}>Publish</button>
                    <button className="btn-xs bg-red-50 text-red-700 hover:bg-red-100" onClick={() => { if (confirm('Delete topic?')) del.mutate(t.id) }}>Delete</button>
                  </div>
                </td>
              </Tr>
            ))}
          </Table>
        </div>
      )}

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Create SNS Topic">
        <div className="space-y-4">
          <div>
            <label className="label">Topic Name</label>
            <input className="input" placeholder="my-topic" value={form.name} onChange={e => setForm(p => ({ ...p, name: e.target.value }))} />
          </div>
          <div>
            <label className="label">Display Name (optional)</label>
            <input className="input" placeholder="My Topic" value={form.display_name} onChange={e => setForm(p => ({ ...p, display_name: e.target.value }))} />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setShowCreate(false)}>Cancel</button>
            <button className="btn-primary" onClick={() => create.mutate()} disabled={create.isPending || !form.name}>
              {create.isPending ? 'Creating…' : 'Create'}
            </button>
          </div>
        </div>
      </Modal>

      <Modal open={!!subscribeTopic} onClose={() => setSubscribeTopic(null)} title={`Subscribe — ${subscribeTopic?.name}`}>
        <div className="space-y-4">
          <div>
            <label className="label">Protocol</label>
            <select className="input" value={subForm.protocol} onChange={e => setSubForm(p => ({ ...p, protocol: e.target.value }))}>
              <option value="sqs">SQS</option>
              <option value="http">HTTP</option>
              <option value="https">HTTPS</option>
              <option value="email">Email</option>
              <option value="lambda">Lambda</option>
            </select>
          </div>
          <div>
            <label className="label">Endpoint</label>
            <input className="input" placeholder={subForm.protocol === 'sqs' ? 'Queue ARN' : subForm.protocol === 'http' ? 'https://...' : 'endpoint'} value={subForm.endpoint} onChange={e => setSubForm(p => ({ ...p, endpoint: e.target.value }))} />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setSubscribeTopic(null)}>Cancel</button>
            <button className="btn-primary" onClick={() => subscribe.mutate()} disabled={subscribe.isPending || !subForm.endpoint}>
              {subscribe.isPending ? 'Subscribing…' : 'Subscribe'}
            </button>
          </div>
        </div>
      </Modal>

      <Modal open={!!publishTopic} onClose={() => setPublishTopic(null)} title={`Publish — ${publishTopic?.name}`}>
        <div className="space-y-4">
          <div>
            <label className="label">Subject (optional)</label>
            <input className="input" placeholder="Message subject" value={pubForm.subject} onChange={e => setPubForm(p => ({ ...p, subject: e.target.value }))} />
          </div>
          <div>
            <label className="label">Message</label>
            <textarea className="input" rows={5} placeholder="Your message here…" value={pubForm.message} onChange={e => setPubForm(p => ({ ...p, message: e.target.value }))} />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setPublishTopic(null)}>Cancel</button>
            <button className="btn-primary" onClick={() => publish.mutate()} disabled={publish.isPending || !pubForm.message}>
              {publish.isPending ? 'Publishing…' : 'Publish'}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  )
}
