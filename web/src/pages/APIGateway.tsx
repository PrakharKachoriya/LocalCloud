import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { apigw } from '@/api/client'
import type { APIGateway as APIGatewayType, APIRoute } from '@/api/client'
import { PageHeader } from '@/components/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Modal } from '@/components/ui/Modal'
import { Table, Tr } from '@/components/ui/Table'
import { Empty } from '@/components/ui/Empty'
import { Spinner } from '@/components/ui/Spinner'
import { fmtDate } from '@/lib/utils'

const HTTP_METHODS = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS', 'ANY']

export default function APIGateway() {
  const qc = useQueryClient()
  const [showCreate, setShowCreate] = useState(false)
  const [selectedApi, setSelectedApi] = useState<APIGatewayType | null>(null)
  const [showAddRoute, setShowAddRoute] = useState(false)
  const [form, setForm] = useState({ name: '', stage: 'dev' })
  const [routeForm, setRouteForm] = useState({ method: 'GET', path: '/', integration_type: 'http', integration_target: '' })
  const [toast, setToast] = useState<{ msg: string; type: 'success' | 'error' } | null>(null)

  const showToast = (msg: string, type: 'success' | 'error' = 'success') => {
    setToast({ msg, type }); setTimeout(() => setToast(null), 3000)
  }

  const { data: apis = [], isLoading } = useQuery({ queryKey: ['apis'], queryFn: apigw.list })
  const { data: routes = [] } = useQuery({
    queryKey: ['api-routes', selectedApi?.id],
    queryFn: () => apigw.routes(selectedApi!.id),
    enabled: !!selectedApi,
  })

  const create = useMutation({
    mutationFn: () => apigw.create(form),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['apis'] }); setShowCreate(false); setForm({ name: '', stage: 'dev' }); showToast('API created') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const del = useMutation({
    mutationFn: (id: string) => apigw.del(id),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['apis'] }); if (selectedApi?.id === del.variables) setSelectedApi(null); showToast('API deleted') },
  })

  const addRoute = useMutation({
    mutationFn: () => apigw.addRoute(selectedApi!.id, routeForm),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['api-routes', selectedApi?.id] }); setShowAddRoute(false); setRouteForm({ method: 'GET', path: '/', integration_type: 'http', integration_target: '' }); showToast('Route added') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const methodColors: Record<string, string> = { GET: 'bg-emerald-100 text-emerald-700', POST: 'bg-blue-100 text-blue-700', PUT: 'bg-amber-100 text-amber-700', PATCH: 'bg-orange-100 text-orange-700', DELETE: 'bg-red-100 text-red-700', ANY: 'bg-violet-100 text-violet-700' }

  return (
    <div>
      {toast && <div className={`fixed top-4 right-4 z-50 px-4 py-2 rounded-lg text-white text-sm ${toast.type === 'error' ? 'bg-red-500' : 'bg-emerald-500'}`}>{toast.msg}</div>}
      <PageHeader title="API Gateway" subtitle={`${apis.length} API${apis.length !== 1 ? 's' : ''}`}
        action={<button className="btn-primary" onClick={() => setShowCreate(true)}>+ Create API</button>} />

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div>
          <h2 className="text-sm font-semibold text-slate-500 uppercase tracking-wide mb-3">APIs</h2>
          {isLoading ? <Spinner /> : apis.length === 0 ? (
            <Empty icon="🔌" title="No APIs" subtitle="Create your first API" action={<button className="btn-primary text-sm" onClick={() => setShowCreate(true)}>Create API</button>} />
          ) : (
            <div className="space-y-2">
              {apis.map((a: APIGatewayType) => (
                <div key={a.id} onClick={() => setSelectedApi(a)}
                  className={`card cursor-pointer transition-all ${selectedApi?.id === a.id ? 'ring-2 ring-blue-500' : 'hover:shadow-md'}`}>
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-slate-800">{a.name}</span>
                    <Badge status="active">{a.stage}</Badge>
                  </div>
                  <p className="text-xs text-slate-400 mt-1">{a.route_count} routes · {fmtDate(a.created_at)}</p>
                  <button className="mt-2 btn-xs bg-red-50 text-red-700 hover:bg-red-100 text-xs" onClick={e => { e.stopPropagation(); if (confirm('Delete API?')) del.mutate(a.id) }}>Delete</button>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="md:col-span-2">
          {selectedApi ? (
            <>
              <div className="flex items-center justify-between mb-3">
                <h2 className="text-sm font-semibold text-slate-500 uppercase tracking-wide">Routes — {selectedApi.name}</h2>
                <button className="btn-primary text-sm" onClick={() => setShowAddRoute(true)}>+ Add Route</button>
              </div>
              <div className="card p-0">
                <Table headers={['Method', 'Path', 'Integration Type', 'Target']}>
                  {routes.length > 0 ? routes.map((r: APIRoute) => (
                    <Tr key={r.id}>
                      <td className="td">
                        <span className={`badge font-mono text-xs font-bold ${methodColors[r.method] ?? 'bg-slate-100 text-slate-600'}`}>{r.method}</span>
                      </td>
                      <td className="td font-mono text-sm">{r.path}</td>
                      <td className="td text-sm text-slate-500">{r.integration_type}</td>
                      <td className="td text-sm text-slate-400 truncate max-w-xs">{r.integration_target}</td>
                    </Tr>
                  )) : (
                    <Tr><td className="td text-center text-slate-400 py-8" colSpan={4 as any}>No routes — add your first route</td></Tr>
                  )}
                </Table>
              </div>
            </>
          ) : (
            <div className="flex items-center justify-center h-48 text-slate-400 text-sm bg-slate-50 rounded-xl border border-slate-100">
              Select an API to view its routes
            </div>
          )}
        </div>
      </div>

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Create API">
        <div className="space-y-4">
          <div>
            <label className="label">API Name</label>
            <input className="input" placeholder="my-api" value={form.name} onChange={e => setForm(p => ({ ...p, name: e.target.value }))} />
          </div>
          <div>
            <label className="label">Stage</label>
            <input className="input" placeholder="dev" value={form.stage} onChange={e => setForm(p => ({ ...p, stage: e.target.value }))} />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setShowCreate(false)}>Cancel</button>
            <button className="btn-primary" onClick={() => create.mutate()} disabled={create.isPending || !form.name}>
              {create.isPending ? 'Creating…' : 'Create'}
            </button>
          </div>
        </div>
      </Modal>

      <Modal open={showAddRoute} onClose={() => setShowAddRoute(false)} title="Add Route">
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label">Method</label>
              <select className="input" value={routeForm.method} onChange={e => setRouteForm(p => ({ ...p, method: e.target.value }))}>
                {HTTP_METHODS.map(m => <option key={m}>{m}</option>)}
              </select>
            </div>
            <div>
              <label className="label">Path</label>
              <input className="input" placeholder="/users/{id}" value={routeForm.path} onChange={e => setRouteForm(p => ({ ...p, path: e.target.value }))} />
            </div>
          </div>
          <div>
            <label className="label">Integration Type</label>
            <select className="input" value={routeForm.integration_type} onChange={e => setRouteForm(p => ({ ...p, integration_type: e.target.value }))}>
              <option value="http">HTTP</option>
              <option value="lambda">Lambda</option>
              <option value="mock">Mock</option>
            </select>
          </div>
          <div>
            <label className="label">Integration Target</label>
            <input className="input" placeholder={routeForm.integration_type === 'lambda' ? 'function-name' : 'http://backend:8080'} value={routeForm.integration_target} onChange={e => setRouteForm(p => ({ ...p, integration_target: e.target.value }))} />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setShowAddRoute(false)}>Cancel</button>
            <button className="btn-primary" onClick={() => addRoute.mutate()} disabled={addRoute.isPending || !routeForm.path}>
              {addRoute.isPending ? 'Adding…' : 'Add Route'}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  )
}
