import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { ecs } from '@/api/client'
import type { ECSCluster, ECSTaskDef, ECSTask } from '@/api/client'
import { PageHeader } from '@/components/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Modal } from '@/components/ui/Modal'
import { Table, Tr } from '@/components/ui/Table'
import { Empty } from '@/components/ui/Empty'
import { Spinner } from '@/components/ui/Spinner'
import { fmtDate, shortId } from '@/lib/utils'

const CPU_OPTIONS = ['256', '512', '1024', '2048', '4096']
const MEMORY_OPTIONS = ['512', '1024', '2048', '4096', '8192']

export default function ECS() {
  const qc = useQueryClient()
  const [showCreateCluster, setShowCreateCluster] = useState(false)
  const [showRegisterTaskDef, setShowRegisterTaskDef] = useState(false)
  const [showRunTask, setShowRunTask] = useState<ECSCluster | null>(null)
  const [selectedCluster, setSelectedCluster] = useState<ECSCluster | null>(null)
  const [clusterForm, setClusterForm] = useState({ name: '' })
  const [taskDefForm, setTaskDefForm] = useState({ family: '', image: '', cpu: '256', memory: '512', command: '', env_vars: '' })
  const [runTaskForm, setRunTaskForm] = useState({ task_definition: '' })
  const [toast, setToast] = useState<{ msg: string; type: 'success' | 'error' } | null>(null)

  const showToast = (msg: string, type: 'success' | 'error' = 'success') => {
    setToast({ msg, type }); setTimeout(() => setToast(null), 3000)
  }

  const { data: clusters = [], isLoading: clustersLoading } = useQuery({ queryKey: ['ecs-clusters'], queryFn: ecs.clusters })
  const { data: taskDefs = [], isLoading: taskDefsLoading } = useQuery({ queryKey: ['ecs-task-defs'], queryFn: ecs.taskDefs })
  const { data: clusterTasks = [] } = useQuery({
    queryKey: ['ecs-tasks', selectedCluster?.id],
    queryFn: () => ecs.tasks(selectedCluster!.id),
    enabled: !!selectedCluster,
    refetchInterval: 5000,
  })

  const createCluster = useMutation({
    mutationFn: () => ecs.createCluster(clusterForm),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['ecs-clusters'] }); setShowCreateCluster(false); setClusterForm({ name: '' }); showToast('Cluster created') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const registerTaskDef = useMutation({
    mutationFn: () => {
      const envObj: Record<string, string> = {}
      taskDefForm.env_vars.split('\n').filter(Boolean).forEach(line => {
        const [k, ...v] = line.split('='); if (k) envObj[k.trim()] = v.join('=').trim()
      })
      return ecs.registerTaskDef({ ...taskDefForm, env_vars: envObj, command: taskDefForm.command ? taskDefForm.command.split(' ') : [] })
    },
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['ecs-task-defs'] }); setShowRegisterTaskDef(false); showToast('Task definition registered') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const runTask = useMutation({
    mutationFn: () => ecs.runTask(showRunTask!.id, runTaskForm),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['ecs-tasks', selectedCluster?.id] }); setShowRunTask(null); showToast('Task started') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const stopTask = useMutation({
    mutationFn: (taskId: string) => ecs.stopTask(taskId),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['ecs-tasks', selectedCluster?.id] }); showToast('Task stopped') },
  })

  return (
    <div>
      {toast && <div className={`fixed top-4 right-4 z-50 px-4 py-2 rounded-lg text-white text-sm ${toast.type === 'error' ? 'bg-red-500' : 'bg-emerald-500'}`}>{toast.msg}</div>}
      <PageHeader title="ECS" subtitle="Clusters and Task Definitions" />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
        <div>
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-slate-500 uppercase tracking-wide">Clusters</h2>
            <button className="btn-primary text-sm" onClick={() => setShowCreateCluster(true)}>+ Create</button>
          </div>
          {clustersLoading ? <Spinner /> : clusters.length === 0 ? (
            <Empty icon="🐳" title="No clusters" subtitle="Create your first ECS cluster" action={<button className="btn-primary" onClick={() => setShowCreateCluster(true)}>Create Cluster</button>} />
          ) : (
            <div className="space-y-2">
              {clusters.map((c: ECSCluster) => (
                <div key={c.id} onClick={() => setSelectedCluster(c)} className={`card cursor-pointer transition-all ${selectedCluster?.id === c.id ? 'ring-2 ring-blue-500' : 'hover:shadow-md'}`}>
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-slate-800">{c.name}</span>
                    <Badge status={c.status} />
                  </div>
                  <div className="flex gap-2 mt-2">
                    <button className="btn-xs bg-blue-50 text-blue-700 hover:bg-blue-100" onClick={e => { e.stopPropagation(); setShowRunTask(c); setRunTaskForm({ task_definition: '' }) }}>Run Task</button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div>
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-slate-500 uppercase tracking-wide">Task Definitions</h2>
            <button className="btn-primary text-sm" onClick={() => setShowRegisterTaskDef(true)}>+ Register</button>
          </div>
          {taskDefsLoading ? <Spinner /> : taskDefs.length === 0 ? (
            <Empty icon="📋" title="No task definitions" subtitle="Register a task definition" action={<button className="btn-primary" onClick={() => setShowRegisterTaskDef(true)}>Register</button>} />
          ) : (
            <div className="card p-0">
              <Table headers={['Family', 'Revision', 'Image', 'CPU', 'Mem', 'Status']}>
                {taskDefs.map((td: ECSTaskDef) => (
                  <Tr key={td.id}>
                    <td className="td font-medium text-slate-800">{td.family}</td>
                    <td className="td text-sm text-slate-500">:{td.revision}</td>
                    <td className="td text-xs text-slate-500 max-w-xs truncate">{td.image}</td>
                    <td className="td text-sm">{td.cpu}</td>
                    <td className="td text-sm">{td.memory}</td>
                    <td className="td"><Badge status={td.status} /></td>
                  </Tr>
                ))}
              </Table>
            </div>
          )}
        </div>
      </div>

      {selectedCluster && (
        <div>
          <h2 className="text-sm font-semibold text-slate-500 uppercase tracking-wide mb-3">Tasks — {selectedCluster.name}</h2>
          <div className="card p-0">
            <Table headers={['Task ID', 'Family', 'Status', 'Started', 'Actions']}>
              {clusterTasks.length > 0 ? clusterTasks.map((t: ECSTask) => (
                <Tr key={t.task_id}>
                  <td className="td font-mono text-xs text-slate-500">{t.task_id.slice(0, 12)}…</td>
                  <td className="td font-medium text-slate-800">{t.family}</td>
                  <td className="td"><Badge status={t.status} /></td>
                  <td className="td text-xs text-slate-400">{fmtDate(t.started_at)}</td>
                  <td className="td">
                    {t.status === 'RUNNING' && (
                      <button className="btn-xs bg-amber-50 text-amber-700 hover:bg-amber-100" onClick={() => stopTask.mutate(t.task_id)}>Stop</button>
                    )}
                  </td>
                </Tr>
              )) : (
                <Tr><td className="td text-center text-slate-400 py-8" colSpan={5 as any}>No tasks running</td></Tr>
              )}
            </Table>
          </div>
        </div>
      )}

      <Modal open={showCreateCluster} onClose={() => setShowCreateCluster(false)} title="Create Cluster">
        <div className="space-y-4">
          <div><label className="label">Cluster Name</label><input className="input" placeholder="my-cluster" value={clusterForm.name} onChange={e => setClusterForm({ name: e.target.value })} /></div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setShowCreateCluster(false)}>Cancel</button>
            <button className="btn-primary" onClick={() => createCluster.mutate()} disabled={createCluster.isPending || !clusterForm.name}>{createCluster.isPending ? 'Creating…' : 'Create'}</button>
          </div>
        </div>
      </Modal>

      <Modal open={showRegisterTaskDef} onClose={() => setShowRegisterTaskDef(false)} title="Register Task Definition" size="lg">
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div><label className="label">Family</label><input className="input" placeholder="my-app" value={taskDefForm.family} onChange={e => setTaskDefForm(p => ({ ...p, family: e.target.value }))} /></div>
            <div><label className="label">Docker Image</label><input className="input font-mono" placeholder="nginx:latest" value={taskDefForm.image} onChange={e => setTaskDefForm(p => ({ ...p, image: e.target.value }))} /></div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div><label className="label">CPU Units</label><select className="input" value={taskDefForm.cpu} onChange={e => setTaskDefForm(p => ({ ...p, cpu: e.target.value }))}>{CPU_OPTIONS.map(c => <option key={c}>{c}</option>)}</select></div>
            <div><label className="label">Memory (MiB)</label><select className="input" value={taskDefForm.memory} onChange={e => setTaskDefForm(p => ({ ...p, memory: e.target.value }))}>{MEMORY_OPTIONS.map(m => <option key={m}>{m}</option>)}</select></div>
          </div>
          <div><label className="label">Command (space-separated)</label><input className="input font-mono" placeholder="python app.py" value={taskDefForm.command} onChange={e => setTaskDefForm(p => ({ ...p, command: e.target.value }))} /></div>
          <div><label className="label">Environment Variables (KEY=VALUE, one per line)</label><textarea className="input font-mono text-xs" rows={4} placeholder={"NODE_ENV=production\nPORT=8080"} value={taskDefForm.env_vars} onChange={e => setTaskDefForm(p => ({ ...p, env_vars: e.target.value }))} /></div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setShowRegisterTaskDef(false)}>Cancel</button>
            <button className="btn-primary" onClick={() => registerTaskDef.mutate()} disabled={registerTaskDef.isPending || !taskDefForm.family || !taskDefForm.image}>{registerTaskDef.isPending ? 'Registering…' : 'Register'}</button>
          </div>
        </div>
      </Modal>

      <Modal open={!!showRunTask} onClose={() => setShowRunTask(null)} title={`Run Task — ${showRunTask?.name}`}>
        <div className="space-y-4">
          <div>
            <label className="label">Task Definition</label>
            <select className="input" value={runTaskForm.task_definition} onChange={e => setRunTaskForm({ task_definition: e.target.value })}>
              <option value="">— select task definition —</option>
              {taskDefs.map((td: ECSTaskDef) => <option key={td.id} value={`${td.family}:${td.revision}`}>{td.family}:{td.revision}</option>)}
            </select>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setShowRunTask(null)}>Cancel</button>
            <button className="btn-primary" onClick={() => runTask.mutate()} disabled={runTask.isPending || !runTaskForm.task_definition}>{runTask.isPending ? 'Starting…' : 'Run Task'}</button>
          </div>
        </div>
      </Modal>
    </div>
  )
}
