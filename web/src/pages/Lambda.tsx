import { useState, useEffect } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { lambda } from '@/api/client'
import type { LambdaFn, Invocation } from '@/api/client'
import { PageHeader } from '@/components/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Modal } from '@/components/ui/Modal'
import { Table, Tr } from '@/components/ui/Table'
import { Empty } from '@/components/ui/Empty'
import { Spinner } from '@/components/ui/Spinner'
import { fmtDate } from '@/lib/utils'

const RUNTIMES = ['python3.11', 'python3.9', 'nodejs18', 'bash']
const DEFAULT_CODE: Record<string, string> = {
  'python3.11': 'def handler(event, context):\n    print("Hello from Lambda!")\n    return {"statusCode": 200, "body": "OK"}\n',
  'python3.9': 'def handler(event, context):\n    print("Hello from Lambda!")\n    return {"statusCode": 200, "body": "OK"}\n',
  'nodejs18': 'exports.handler = async (event) => {\n  console.log("Hello from Lambda!")\n  return { statusCode: 200, body: "OK" }\n}\n',
  'bash': '#!/bin/bash\necho "Hello from Lambda!"\n',
}

export default function Lambda() {
  const qc = useQueryClient()
  const [showCreate, setShowCreate] = useState(false)
  const [form, setForm] = useState({ name: '', runtime: 'python3.11', code: DEFAULT_CODE['python3.11'], timeout: 30, memory_mb: 128, description: '' })
  const [invokeResult, setInvokeResult] = useState<{ fnId: string; inv: Invocation | null; loading: boolean } | null>(null)
  const [toast, setToast] = useState<{ msg: string; type: 'success' | 'error' } | null>(null)

  const showToast = (msg: string, type: 'success' | 'error' = 'success') => {
    setToast({ msg, type }); setTimeout(() => setToast(null), 3000)
  }

  const { data: functions = [], isLoading } = useQuery({ queryKey: ['lambda-functions'], queryFn: lambda.list })

  const create = useMutation({
    mutationFn: () => lambda.create(form),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['lambda-functions'] }); setShowCreate(false); setForm({ name: '', runtime: 'python3.11', code: DEFAULT_CODE['python3.11'], timeout: 30, memory_mb: 128, description: '' }); showToast('Function created') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const del = useMutation({
    mutationFn: (id: string) => lambda.del(id),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['lambda-functions'] }); showToast('Function deleted') },
  })

  async function handleInvoke(fn: LambdaFn) {
    setInvokeResult({ fnId: fn.id, inv: null, loading: true })
    try {
      const { invocation_id } = await lambda.invoke(fn.id)
      let attempts = 0
      const poll = async () => {
        const inv = await lambda.pollInv(invocation_id)
        if (inv.status === 'pending' || inv.status === 'running') {
          if (attempts++ < 30) setTimeout(poll, 1000)
        } else {
          setInvokeResult(prev => prev ? { ...prev, inv, loading: false } : null)
        }
      }
      poll()
    } catch (e: any) {
      showToast(e.message, 'error')
      setInvokeResult(null)
    }
  }

  return (
    <div>
      {toast && <div className={`fixed top-4 right-4 z-50 px-4 py-2 rounded-lg text-white text-sm ${toast.type === 'error' ? 'bg-red-500' : 'bg-emerald-500'}`}>{toast.msg}</div>}
      <PageHeader title="Lambda Functions" subtitle={`${functions.length} function${functions.length !== 1 ? 's' : ''}`}
        action={<button className="btn-primary" onClick={() => setShowCreate(true)}>+ Create Function</button>} />

      {isLoading ? <div className="flex justify-center py-20"><Spinner /></div> : functions.length === 0 ? (
        <Empty icon="λ" title="No functions" subtitle="Create your first Lambda function" action={<button className="btn-primary" onClick={() => setShowCreate(true)}>Create Function</button>} />
      ) : (
        <div className="card p-0">
          <Table headers={['Name', 'Runtime', 'Status', 'Invocations', 'Timeout', 'Memory', 'Actions']}>
            {functions.map((fn: LambdaFn) => (
              <Tr key={fn.id}>
                <td className="td">
                  <div className="font-medium text-slate-800">{fn.name}</div>
                  {fn.description && <div className="text-xs text-slate-400">{fn.description}</div>}
                </td>
                <td className="td"><Badge status="active">{fn.runtime}</Badge></td>
                <td className="td"><Badge status={fn.status} /></td>
                <td className="td text-sm text-slate-600">{fn.invocation_count}</td>
                <td className="td text-sm text-slate-500">{fn.timeout}s</td>
                <td className="td text-sm text-slate-500">{fn.memory_mb} MB</td>
                <td className="td">
                  <div className="flex gap-1">
                    <button className="btn-xs bg-blue-50 text-blue-700 hover:bg-blue-100" onClick={() => handleInvoke(fn)}>Invoke</button>
                    <button className="btn-xs bg-red-50 text-red-700 hover:bg-red-100" onClick={() => { if (confirm('Delete function?')) del.mutate(fn.id) }}>Delete</button>
                  </div>
                </td>
              </Tr>
            ))}
          </Table>
        </div>
      )}

      {invokeResult && (
        <div className="card mt-4">
          <div className="flex items-center justify-between mb-3">
            <h3 className="font-semibold text-slate-700">Invocation Result</h3>
            <button className="text-slate-400 hover:text-slate-600 text-lg" onClick={() => setInvokeResult(null)}>×</button>
          </div>
          {invokeResult.loading ? (
            <div className="flex items-center gap-2 text-sm text-slate-500"><Spinner /> Running…</div>
          ) : invokeResult.inv ? (
            <div className="space-y-2">
              <div className="flex gap-4 text-sm">
                <span><span className="text-slate-400">Status:</span> <Badge status={invokeResult.inv.status} /></span>
                <span><span className="text-slate-400">Duration:</span> <strong>{invokeResult.inv.duration_ms}ms</strong></span>
                <span><span className="text-slate-400">Exit code:</span> <strong>{invokeResult.inv.exit_code ?? '—'}</strong></span>
              </div>
              <pre className="bg-slate-900 text-emerald-400 rounded-lg p-4 text-xs overflow-auto max-h-48 font-mono">{invokeResult.inv.logs || '(no output)'}</pre>
            </div>
          ) : null}
        </div>
      )}

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Create Function" size="lg">
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label">Function Name</label>
              <input className="input" placeholder="my-function" value={form.name} onChange={e => setForm(p => ({ ...p, name: e.target.value }))} />
            </div>
            <div>
              <label className="label">Runtime</label>
              <select className="input" value={form.runtime} onChange={e => setForm(p => ({ ...p, runtime: e.target.value, code: DEFAULT_CODE[e.target.value] || '' }))}>
                {RUNTIMES.map(r => <option key={r}>{r}</option>)}
              </select>
            </div>
          </div>
          <div>
            <label className="label">Description (optional)</label>
            <input className="input" placeholder="What does this function do?" value={form.description} onChange={e => setForm(p => ({ ...p, description: e.target.value }))} />
          </div>
          <div>
            <label className="label">Code</label>
            <textarea className="input font-mono text-xs" rows={10} value={form.code} onChange={e => setForm(p => ({ ...p, code: e.target.value }))} />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label">Timeout (seconds)</label>
              <input type="number" className="input" value={form.timeout} min={1} max={900} onChange={e => setForm(p => ({ ...p, timeout: +e.target.value }))} />
            </div>
            <div>
              <label className="label">Memory (MB)</label>
              <select className="input" value={form.memory_mb} onChange={e => setForm(p => ({ ...p, memory_mb: +e.target.value }))}>
                {[128, 256, 512, 1024, 2048, 3008].map(m => <option key={m}>{m}</option>)}
              </select>
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setShowCreate(false)}>Cancel</button>
            <button className="btn-primary" onClick={() => create.mutate()} disabled={create.isPending || !form.name || !form.code}>
              {create.isPending ? 'Creating…' : 'Create Function'}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  )
}
