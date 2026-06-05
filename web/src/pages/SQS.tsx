import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { sqsApi } from '@/api/client'
import type { SQSQueue, SQSMsg } from '@/api/client'
import { PageHeader } from '@/components/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Modal } from '@/components/ui/Modal'
import { Table, Tr } from '@/components/ui/Table'
import { Empty } from '@/components/ui/Empty'
import { Spinner } from '@/components/ui/Spinner'
import { fmtDate } from '@/lib/utils'

export default function SQS() {
  const qc = useQueryClient()
  const [showCreate, setShowCreate] = useState(false)
  const [form, setForm] = useState({ name: '', visibility_timeout: 30, message_retention: 345600 })
  const [sendTarget, setSendTarget] = useState<SQSQueue | null>(null)
  const [sendBody, setSendBody] = useState('')
  const [receiveResult, setReceiveResult] = useState<{ queue: SQSQueue; msgs: SQSMsg[] } | null>(null)
  const [toast, setToast] = useState<{ msg: string; type: 'success' | 'error' } | null>(null)

  const showToast = (msg: string, type: 'success' | 'error' = 'success') => {
    setToast({ msg, type }); setTimeout(() => setToast(null), 3000)
  }

  const { data: queues = [], isLoading } = useQuery({ queryKey: ['sqs-queues'], queryFn: sqsApi.list })

  const create = useMutation({
    mutationFn: () => sqsApi.create(form),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['sqs-queues'] }); setShowCreate(false); setForm({ name: '', visibility_timeout: 30, message_retention: 345600 }); showToast('Queue created') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const del = useMutation({
    mutationFn: (id: string) => sqsApi.del(id),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['sqs-queues'] }); showToast('Queue deleted') },
  })

  const send = useMutation({
    mutationFn: () => sqsApi.send(sendTarget!.id, sendBody),
    onSuccess: () => { setSendTarget(null); setSendBody(''); showToast('Message sent') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  async function handleReceive(q: SQSQueue) {
    try {
      const { messages } = await sqsApi.receive(q.id, 5)
      setReceiveResult({ queue: q, msgs: messages })
    } catch (e: any) {
      showToast(e.message, 'error')
    }
  }

  async function handleAck(msg: SQSMsg) {
    try {
      await sqsApi.ack(receiveResult!.queue.id, msg.receipt_handle)
      setReceiveResult(prev => prev ? { ...prev, msgs: prev.msgs.filter(m => m.message_id !== msg.message_id) } : null)
      showToast('Message deleted')
    } catch (e: any) {
      showToast(e.message, 'error')
    }
  }

  return (
    <div>
      {toast && <div className={`fixed top-4 right-4 z-50 px-4 py-2 rounded-lg text-white text-sm ${toast.type === 'error' ? 'bg-red-500' : 'bg-emerald-500'}`}>{toast.msg}</div>}
      <PageHeader title="SQS Queues" subtitle={`${queues.length} queue${queues.length !== 1 ? 's' : ''}`}
        action={<button className="btn-primary" onClick={() => setShowCreate(true)}>+ Create Queue</button>} />

      {isLoading ? <div className="flex justify-center py-20"><Spinner /></div> : queues.length === 0 ? (
        <Empty icon="📬" title="No queues" subtitle="Create your first SQS queue" action={<button className="btn-primary" onClick={() => setShowCreate(true)}>Create Queue</button>} />
      ) : (
        <div className="card p-0">
          <Table headers={['Name', 'Visibility Timeout', 'Retention', 'Created', 'Actions']}>
            {queues.map((q: SQSQueue) => (
              <Tr key={q.id}>
                <td className="td">
                  <div className="font-medium text-slate-800">{q.name}</div>
                  <div className="font-mono text-xs text-slate-400">arn:lc:sqs:local-1:000000:{q.name}</div>
                </td>
                <td className="td text-sm text-slate-600">{q.visibility_timeout}s</td>
                <td className="td text-sm text-slate-500">{Math.floor(q.message_retention / 86400)}d</td>
                <td className="td text-xs text-slate-400">{fmtDate(q.created_at)}</td>
                <td className="td">
                  <div className="flex gap-1 flex-wrap">
                    <button className="btn-xs bg-blue-50 text-blue-700 hover:bg-blue-100" onClick={() => { setSendTarget(q); setSendBody('') }}>Send</button>
                    <button className="btn-xs bg-violet-50 text-violet-700 hover:bg-violet-100" onClick={() => handleReceive(q)}>Receive</button>
                    <button className="btn-xs bg-red-50 text-red-700 hover:bg-red-100" onClick={() => { if (confirm('Delete queue?')) del.mutate(q.id) }}>Delete</button>
                  </div>
                </td>
              </Tr>
            ))}
          </Table>
        </div>
      )}

      {receiveResult && (
        <div className="card mt-4">
          <div className="flex items-center justify-between mb-3">
            <h3 className="font-semibold text-slate-700">Messages from {receiveResult.queue.name}</h3>
            <button className="text-slate-400 hover:text-slate-600 text-lg" onClick={() => setReceiveResult(null)}>×</button>
          </div>
          {receiveResult.msgs.length === 0 ? (
            <p className="text-sm text-slate-400 text-center py-4">No messages available</p>
          ) : (
            <div className="space-y-2">
              {receiveResult.msgs.map(m => (
                <div key={m.message_id} className="bg-slate-50 rounded-lg p-3 flex items-start justify-between gap-3">
                  <div className="flex-1 min-w-0">
                    <p className="text-xs text-slate-400 font-mono mb-1">{m.message_id}</p>
                    <p className="text-sm text-slate-700 break-all">{m.body}</p>
                    <p className="text-xs text-slate-400 mt-1">Received {m.receive_count} time{m.receive_count !== 1 ? 's' : ''}</p>
                  </div>
                  <button className="btn-xs bg-red-50 text-red-700 hover:bg-red-100 shrink-0" onClick={() => handleAck(m)}>Delete</button>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Create Queue">
        <div className="space-y-4">
          <div>
            <label className="label">Queue Name</label>
            <input className="input" placeholder="my-queue" value={form.name} onChange={e => setForm(p => ({ ...p, name: e.target.value }))} />
          </div>
          <div>
            <label className="label">Visibility Timeout (seconds)</label>
            <input type="number" className="input" value={form.visibility_timeout} onChange={e => setForm(p => ({ ...p, visibility_timeout: +e.target.value }))} />
          </div>
          <div>
            <label className="label">Message Retention (seconds)</label>
            <select className="input" value={form.message_retention} onChange={e => setForm(p => ({ ...p, message_retention: +e.target.value }))}>
              <option value={3600}>1 hour</option>
              <option value={86400}>1 day</option>
              <option value={345600}>4 days</option>
              <option value={1209600}>14 days</option>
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

      <Modal open={!!sendTarget} onClose={() => setSendTarget(null)} title={`Send Message — ${sendTarget?.name}`}>
        <div className="space-y-4">
          <div>
            <label className="label">Message Body</label>
            <textarea className="input" rows={5} placeholder='{"key": "value"}' value={sendBody} onChange={e => setSendBody(e.target.value)} />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setSendTarget(null)}>Cancel</button>
            <button className="btn-primary" onClick={() => send.mutate()} disabled={send.isPending || !sendBody}>
              {send.isPending ? 'Sending…' : 'Send Message'}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  )
}
