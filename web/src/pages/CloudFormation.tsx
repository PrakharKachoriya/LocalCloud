import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { cloudformation } from '@/api/client'
import type { CFStack, CFResource } from '@/api/client'
import { PageHeader } from '@/components/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Modal } from '@/components/ui/Modal'
import { Table, Tr } from '@/components/ui/Table'
import { Empty } from '@/components/ui/Empty'
import { Spinner } from '@/components/ui/Spinner'
import { fmtDate, shortId } from '@/lib/utils'

const EXAMPLE_TEMPLATE = `AWSTemplateFormatVersion: '2010-09-09'
Description: Sample LocalCloud Stack

Parameters:
  BucketName:
    Type: String
    Default: my-cf-bucket

Resources:
  MyBucket:
    Type: AWS::S3::Bucket
    Properties:
      BucketName: !Ref BucketName

  MyQueue:
    Type: AWS::SQS::Queue
    Properties:
      QueueName: my-cf-queue

Outputs:
  BucketArn:
    Value: !GetAtt MyBucket.Arn
`

export default function CloudFormation() {
  const qc = useQueryClient()
  const [showCreate, setShowCreate] = useState(false)
  const [selectedStack, setSelectedStack] = useState<CFStack | null>(null)
  const [form, setForm] = useState({ name: '', template_body: EXAMPLE_TEMPLATE })
  const [toast, setToast] = useState<{ msg: string; type: 'success' | 'error' } | null>(null)

  const showToast = (msg: string, type: 'success' | 'error' = 'success') => {
    setToast({ msg, type }); setTimeout(() => setToast(null), 3000)
  }

  const { data: stacks = [], isLoading } = useQuery({ queryKey: ['cf-stacks'], queryFn: cloudformation.list })
  const { data: stackDetail } = useQuery({
    queryKey: ['cf-stack-detail', selectedStack?.id],
    queryFn: () => cloudformation.describe(selectedStack!.id),
    enabled: !!selectedStack,
  })

  const create = useMutation({
    mutationFn: () => cloudformation.create(form),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['cf-stacks'] }); setShowCreate(false); setForm({ name: '', template_body: EXAMPLE_TEMPLATE }); showToast('Stack creation initiated') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const del = useMutation({
    mutationFn: (id: string) => cloudformation.del(id),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['cf-stacks'] }); if (selectedStack?.id === del.variables) setSelectedStack(null); showToast('Stack deletion initiated') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const resources: CFResource[] = stackDetail?.resources ?? []

  return (
    <div>
      {toast && <div className={`fixed top-4 right-4 z-50 px-4 py-2 rounded-lg text-white text-sm ${toast.type === 'error' ? 'bg-red-500' : 'bg-emerald-500'}`}>{toast.msg}</div>}
      <PageHeader title="CloudFormation" subtitle={`${stacks.length} stack${stacks.length !== 1 ? 's' : ''}`}
        action={<button className="btn-primary" onClick={() => setShowCreate(true)}>+ Create Stack</button>} />

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div>
          <h2 className="text-sm font-semibold text-slate-500 uppercase tracking-wide mb-3">Stacks</h2>
          {isLoading ? <Spinner /> : stacks.length === 0 ? (
            <Empty icon="📦" title="No stacks" subtitle="Deploy infrastructure as code" action={<button className="btn-primary text-sm" onClick={() => setShowCreate(true)}>Create Stack</button>} />
          ) : (
            <div className="space-y-2">
              {stacks.map((s: CFStack) => (
                <div key={s.id} onClick={() => setSelectedStack(s)}
                  className={`card cursor-pointer transition-all ${selectedStack?.id === s.id ? 'ring-2 ring-blue-500' : 'hover:shadow-md'}`}>
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-slate-800">{s.name}</span>
                    <Badge status={s.status} />
                  </div>
                  <p className="text-xs text-slate-400 mt-1">{fmtDate(s.created_at)}</p>
                  <button className="mt-2 btn-xs bg-red-50 text-red-700 hover:bg-red-100" onClick={e => { e.stopPropagation(); if (confirm('Delete stack?')) del.mutate(s.id) }}>Delete</button>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="md:col-span-2">
          {selectedStack ? (
            <>
              <h2 className="text-sm font-semibold text-slate-500 uppercase tracking-wide mb-3">Resources — {selectedStack.name}</h2>

              {Object.keys(selectedStack.outputs ?? {}).length > 0 && (
                <div className="card mb-4">
                  <p className="text-sm font-semibold text-slate-600 mb-2">Outputs</p>
                  <div className="space-y-1">
                    {Object.entries(selectedStack.outputs).map(([k, v]) => (
                      <div key={k} className="flex items-center gap-2 text-sm">
                        <span className="text-slate-500 font-mono">{k}:</span>
                        <span className="text-slate-700 font-mono">{v}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div className="card p-0">
                <Table headers={['Logical ID', 'Type', 'Physical ID', 'Status']}>
                  {resources.length > 0 ? resources.map((r: CFResource) => (
                    <Tr key={r.id}>
                      <td className="td font-medium text-slate-800">{r.logical_id}</td>
                      <td className="td text-xs text-slate-500">{r.resource_type}</td>
                      <td className="td font-mono text-xs text-slate-400">{r.physical_id || '—'}</td>
                      <td className="td"><Badge status={r.status} /></td>
                    </Tr>
                  )) : (
                    <Tr><td className="td text-center text-slate-400 py-8" colSpan={4 as any}>No resources yet</td></Tr>
                  )}
                </Table>
              </div>
            </>
          ) : (
            <div className="flex items-center justify-center h-48 text-slate-400 text-sm bg-slate-50 rounded-xl border border-slate-100">
              Select a stack to view resources
            </div>
          )}
        </div>
      </div>

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Create Stack" size="lg">
        <div className="space-y-4">
          <div><label className="label">Stack Name</label><input className="input" placeholder="my-stack" value={form.name} onChange={e => setForm(p => ({ ...p, name: e.target.value }))} /></div>
          <div>
            <label className="label">Template (YAML)</label>
            <textarea className="input font-mono text-xs" rows={14} value={form.template_body} onChange={e => setForm(p => ({ ...p, template_body: e.target.value }))} />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setShowCreate(false)}>Cancel</button>
            <button className="btn-primary" onClick={() => create.mutate()} disabled={create.isPending || !form.name || !form.template_body}>
              {create.isPending ? 'Creating…' : 'Create Stack'}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  )
}
