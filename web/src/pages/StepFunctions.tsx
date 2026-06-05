import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { sf } from '@/api/client'
import type { SFStateMachine, SFExecution } from '@/api/client'
import { PageHeader } from '@/components/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Modal } from '@/components/ui/Modal'
import { Table, Tr } from '@/components/ui/Table'
import { Empty } from '@/components/ui/Empty'
import { Spinner } from '@/components/ui/Spinner'
import { fmtDate, shortId } from '@/lib/utils'

const DEFAULT_ASL = JSON.stringify({
  Comment: 'A simple state machine',
  StartAt: 'HelloState',
  States: {
    HelloState: {
      Type: 'Pass',
      Result: 'Hello, World!',
      End: true
    }
  }
}, null, 2)

export default function StepFunctions() {
  const qc = useQueryClient()
  const [showCreate, setShowCreate] = useState(false)
  const [selectedSM, setSelectedSM] = useState<SFStateMachine | null>(null)
  const [showStartExec, setShowStartExec] = useState(false)
  const [viewLogs, setViewLogs] = useState<SFExecution | null>(null)
  const [form, setForm] = useState({ name: '', definition: DEFAULT_ASL })
  const [execInput, setExecInput] = useState('{}')
  const [toast, setToast] = useState<{ msg: string; type: 'success' | 'error' } | null>(null)

  const showToast = (msg: string, type: 'success' | 'error' = 'success') => {
    setToast({ msg, type }); setTimeout(() => setToast(null), 3000)
  }

  const { data: stateMachines = [], isLoading } = useQuery({ queryKey: ['state-machines'], queryFn: sf.list })
  const { data: executions = [], isLoading: execsLoading } = useQuery({
    queryKey: ['executions', selectedSM?.id],
    queryFn: () => sf.executions(selectedSM!.id),
    enabled: !!selectedSM,
    refetchInterval: selectedSM ? 3000 : false,
  })

  const create = useMutation({
    mutationFn: () => sf.create(form),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['state-machines'] }); setShowCreate(false); setForm({ name: '', definition: DEFAULT_ASL }); showToast('State machine created') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const del = useMutation({
    mutationFn: (id: string) => sf.del(id),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['state-machines'] }); if (selectedSM?.id === del.variables) setSelectedSM(null); showToast('State machine deleted') },
  })

  const startExecution = useMutation({
    mutationFn: () => sf.start(selectedSM!.id, execInput),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['executions', selectedSM?.id] }); setShowStartExec(false); showToast('Execution started') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  return (
    <div>
      {toast && <div className={`fixed top-4 right-4 z-50 px-4 py-2 rounded-lg text-white text-sm ${toast.type === 'error' ? 'bg-red-500' : 'bg-emerald-500'}`}>{toast.msg}</div>}
      <PageHeader title="Step Functions" subtitle={`${stateMachines.length} state machine${stateMachines.length !== 1 ? 's' : ''}`}
        action={<button className="btn-primary" onClick={() => setShowCreate(true)}>+ Create State Machine</button>} />

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div>
          <h2 className="text-sm font-semibold text-slate-500 uppercase tracking-wide mb-3">State Machines</h2>
          {isLoading ? <Spinner /> : stateMachines.length === 0 ? (
            <Empty icon="🔀" title="No state machines" subtitle="Create your first state machine" action={<button className="btn-primary text-sm" onClick={() => setShowCreate(true)}>Create</button>} />
          ) : (
            <div className="space-y-2">
              {stateMachines.map((sm: SFStateMachine) => (
                <div key={sm.id} onClick={() => setSelectedSM(sm)}
                  className={`card cursor-pointer transition-all ${selectedSM?.id === sm.id ? 'ring-2 ring-blue-500' : 'hover:shadow-md'}`}>
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-slate-800">{sm.name}</span>
                    <Badge status={sm.status} />
                  </div>
                  <p className="text-xs text-slate-400 mt-1">{fmtDate(sm.created_at)}</p>
                  <button className="mt-2 btn-xs bg-red-50 text-red-700 hover:bg-red-100" onClick={e => { e.stopPropagation(); if (confirm('Delete state machine?')) del.mutate(sm.id) }}>Delete</button>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="md:col-span-2">
          {selectedSM ? (
            <>
              <div className="flex items-center justify-between mb-3">
                <h2 className="text-sm font-semibold text-slate-500 uppercase tracking-wide">Executions — {selectedSM.name}</h2>
                <button className="btn-primary text-sm" onClick={() => { setShowStartExec(true); setExecInput('{}') }}>Start Execution</button>
              </div>
              {execsLoading ? <Spinner /> : (
                <div className="card p-0">
                  <Table headers={['Execution ID', 'Status', 'Current State', 'Started', 'Logs']}>
                    {executions.length > 0 ? executions.map((e: SFExecution) => (
                      <Tr key={e.id}>
                        <td className="td font-mono text-xs text-slate-500">{e.id.slice(0, 16)}…</td>
                        <td className="td"><Badge status={e.status} /></td>
                        <td className="td text-sm text-slate-600">{e.current_state || '—'}</td>
                        <td className="td text-xs text-slate-400">{fmtDate(e.started_at)}</td>
                        <td className="td">
                          <button className="btn-xs bg-slate-50 text-slate-700 hover:bg-slate-100" onClick={() => setViewLogs(e)}>Logs</button>
                        </td>
                      </Tr>
                    )) : (
                      <Tr><td className="td text-center text-slate-400 py-8" colSpan={5 as any}>No executions yet</td></Tr>
                    )}
                  </Table>
                </div>
              )}
            </>
          ) : (
            <div className="flex items-center justify-center h-48 text-slate-400 text-sm bg-slate-50 rounded-xl border border-slate-100">
              Select a state machine to view executions
            </div>
          )}
        </div>
      </div>

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Create State Machine" size="lg">
        <div className="space-y-4">
          <div><label className="label">Name</label><input className="input" placeholder="my-state-machine" value={form.name} onChange={e => setForm(p => ({ ...p, name: e.target.value }))} /></div>
          <div><label className="label">ASL Definition (JSON)</label><textarea className="input font-mono text-xs" rows={12} value={form.definition} onChange={e => setForm(p => ({ ...p, definition: e.target.value }))} /></div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setShowCreate(false)}>Cancel</button>
            <button className="btn-primary" onClick={() => create.mutate()} disabled={create.isPending || !form.name}>{create.isPending ? 'Creating…' : 'Create'}</button>
          </div>
        </div>
      </Modal>

      <Modal open={showStartExec} onClose={() => setShowStartExec(false)} title="Start Execution">
        <div className="space-y-4">
          <div><label className="label">Input (JSON)</label><textarea className="input font-mono text-sm" rows={5} value={execInput} onChange={e => setExecInput(e.target.value)} /></div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setShowStartExec(false)}>Cancel</button>
            <button className="btn-primary" onClick={() => startExecution.mutate()} disabled={startExecution.isPending}>{startExecution.isPending ? 'Starting…' : 'Start'}</button>
          </div>
        </div>
      </Modal>

      <Modal open={!!viewLogs} onClose={() => setViewLogs(null)} title="Execution Logs" size="lg">
        {viewLogs && (
          <div className="space-y-4">
            <div className="flex gap-4 text-sm">
              <span><span className="text-slate-400">Status:</span> <Badge status={viewLogs.status} /></span>
              <span><span className="text-slate-400">State:</span> <strong>{viewLogs.current_state || '—'}</strong></span>
            </div>
            {viewLogs.output_json && (
              <div>
                <p className="label mb-1">Output</p>
                <pre className="bg-slate-900 text-emerald-400 rounded-lg p-3 text-xs overflow-auto max-h-32 font-mono">{viewLogs.output_json}</pre>
              </div>
            )}
            <div>
              <p className="label mb-1">Execution Log</p>
              <pre className="bg-slate-900 text-slate-300 rounded-lg p-3 text-xs overflow-auto max-h-48 font-mono">{viewLogs.execution_log || '(no log output)'}</pre>
            </div>
          </div>
        )}
        <div className="flex justify-end mt-4"><button className="btn-ghost" onClick={() => setViewLogs(null)}>Close</button></div>
      </Modal>
    </div>
  )
}
