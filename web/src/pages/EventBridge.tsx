import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { eventbridge } from '@/api/client'
import type { EventBus, EventRule } from '@/api/client'
import { PageHeader } from '@/components/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Modal } from '@/components/ui/Modal'
import { Table, Tr } from '@/components/ui/Table'
import { Empty } from '@/components/ui/Empty'
import { Spinner } from '@/components/ui/Spinner'
import { fmtDate } from '@/lib/utils'

const DEFAULT_PATTERN = JSON.stringify({ source: ['my.app'], 'detail-type': ['UserCreated'] }, null, 2)
const DEFAULT_EVENT = JSON.stringify({ source: 'my.app', 'detail-type': 'UserCreated', detail: { userId: '123', email: 'alice@example.com' } }, null, 2)

export default function EventBridge() {
  const qc = useQueryClient()
  const [showCreate, setShowCreate] = useState(false)
  const [selectedBus, setSelectedBus] = useState<EventBus | null>(null)
  const [showAddRule, setShowAddRule] = useState(false)
  const [showPutEvent, setShowPutEvent] = useState(false)
  const [busForm, setBusForm] = useState({ name: '' })
  const [ruleForm, setRuleForm] = useState({ name: '', rule_type: 'pattern', schedule_expression: 'rate(5 minutes)', event_pattern: DEFAULT_PATTERN })
  const [eventJson, setEventJson] = useState(DEFAULT_EVENT)
  const [eventResult, setEventResult] = useState<string | null>(null)
  const [toast, setToast] = useState<{ msg: string; type: 'success' | 'error' } | null>(null)

  const showToast = (msg: string, type: 'success' | 'error' = 'success') => {
    setToast({ msg, type }); setTimeout(() => setToast(null), 3000)
  }

  const { data: buses = [], isLoading } = useQuery({ queryKey: ['event-buses'], queryFn: eventbridge.buses })
  const { data: rules = [] } = useQuery({
    queryKey: ['event-rules', selectedBus?.id],
    queryFn: async () => {
      // Get rules from bus detail — fallback to empty
      const bus = await eventbridge.buses()
      return [] as EventRule[]
    },
    enabled: !!selectedBus,
  })

  const createBus = useMutation({
    mutationFn: () => eventbridge.create(busForm),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['event-buses'] }); setShowCreate(false); setBusForm({ name: '' }); showToast('Event bus created') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const addRule = useMutation({
    mutationFn: () => eventbridge.createRule(selectedBus!.id, ruleForm),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['event-rules', selectedBus?.id] }); setShowAddRule(false); showToast('Rule created') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  async function handlePutEvent() {
    try {
      const parsed = JSON.parse(eventJson)
      const result = await eventbridge.putEvent(selectedBus!.id, parsed)
      setEventResult(JSON.stringify(result, null, 2))
      showToast('Event sent')
    } catch (e: any) {
      showToast(e.message, 'error')
    }
  }

  return (
    <div>
      {toast && <div className={`fixed top-4 right-4 z-50 px-4 py-2 rounded-lg text-white text-sm ${toast.type === 'error' ? 'bg-red-500' : 'bg-emerald-500'}`}>{toast.msg}</div>}
      <PageHeader title="EventBridge" subtitle={`${buses.length} event bus${buses.length !== 1 ? 'es' : ''}`}
        action={<button className="btn-primary" onClick={() => setShowCreate(true)}>+ Create Bus</button>} />

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div>
          <h2 className="text-sm font-semibold text-slate-500 uppercase tracking-wide mb-3">Event Buses</h2>
          {isLoading ? <Spinner /> : buses.length === 0 ? (
            <Empty icon="🚌" title="No event buses" subtitle="Create an event bus" action={<button className="btn-primary text-sm" onClick={() => setShowCreate(true)}>Create Bus</button>} />
          ) : (
            <div className="space-y-2">
              {buses.map((b: EventBus) => (
                <div key={b.id} onClick={() => setSelectedBus(b)}
                  className={`card cursor-pointer transition-all ${selectedBus?.id === b.id ? 'ring-2 ring-blue-500' : 'hover:shadow-md'}`}>
                  <div className="font-medium text-slate-800">{b.name}</div>
                  <p className="text-xs text-slate-400 mt-1">{fmtDate(b.created_at)}</p>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="md:col-span-2">
          {selectedBus ? (
            <>
              <div className="flex items-center justify-between mb-3 flex-wrap gap-2">
                <h2 className="text-sm font-semibold text-slate-500 uppercase tracking-wide">Rules — {selectedBus.name}</h2>
                <div className="flex gap-2">
                  <button className="btn-xs bg-violet-50 text-violet-700 hover:bg-violet-100" onClick={() => { setShowPutEvent(true); setEventResult(null) }}>Put Event</button>
                  <button className="btn-primary text-sm" onClick={() => setShowAddRule(true)}>+ Add Rule</button>
                </div>
              </div>
              <div className="card p-0">
                <Table headers={['Name', 'Type', 'Expression/Pattern', 'State', 'Last Fired']}>
                  {rules.length > 0 ? rules.map((r: EventRule) => (
                    <Tr key={r.id}>
                      <td className="td font-medium text-slate-800">{r.name}</td>
                      <td className="td"><Badge status="active">{r.rule_type}</Badge></td>
                      <td className="td font-mono text-xs text-slate-500 max-w-xs truncate">
                        {r.rule_type === 'schedule' ? r.schedule_expression : r.event_pattern}
                      </td>
                      <td className="td"><Badge status={r.state} /></td>
                      <td className="td text-xs text-slate-400">{r.last_fired_at ? fmtDate(r.last_fired_at) : '—'}</td>
                    </Tr>
                  )) : (
                    <Tr><td className="td text-center text-slate-400 py-8" colSpan={5 as any}>No rules — add your first rule</td></Tr>
                  )}
                </Table>
              </div>
            </>
          ) : (
            <div className="flex items-center justify-center h-48 text-slate-400 text-sm bg-slate-50 rounded-xl border border-slate-100">
              Select an event bus to manage rules
            </div>
          )}
        </div>
      </div>

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Create Event Bus">
        <div className="space-y-4">
          <div><label className="label">Bus Name</label><input className="input" placeholder="my-event-bus" value={busForm.name} onChange={e => setBusForm({ name: e.target.value })} /></div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setShowCreate(false)}>Cancel</button>
            <button className="btn-primary" onClick={() => createBus.mutate()} disabled={createBus.isPending || !busForm.name}>{createBus.isPending ? 'Creating…' : 'Create'}</button>
          </div>
        </div>
      </Modal>

      <Modal open={showAddRule} onClose={() => setShowAddRule(false)} title="Add Rule" size="lg">
        <div className="space-y-4">
          <div><label className="label">Rule Name</label><input className="input" placeholder="my-rule" value={ruleForm.name} onChange={e => setRuleForm(p => ({ ...p, name: e.target.value }))} /></div>
          <div>
            <label className="label">Rule Type</label>
            <select className="input" value={ruleForm.rule_type} onChange={e => setRuleForm(p => ({ ...p, rule_type: e.target.value }))}>
              <option value="pattern">Event Pattern</option>
              <option value="schedule">Schedule</option>
            </select>
          </div>
          {ruleForm.rule_type === 'schedule' ? (
            <div><label className="label">Schedule Expression</label><input className="input font-mono" placeholder="rate(5 minutes)" value={ruleForm.schedule_expression} onChange={e => setRuleForm(p => ({ ...p, schedule_expression: e.target.value }))} /></div>
          ) : (
            <div><label className="label">Event Pattern (JSON)</label><textarea className="input font-mono text-xs" rows={6} value={ruleForm.event_pattern} onChange={e => setRuleForm(p => ({ ...p, event_pattern: e.target.value }))} /></div>
          )}
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setShowAddRule(false)}>Cancel</button>
            <button className="btn-primary" onClick={() => addRule.mutate()} disabled={addRule.isPending || !ruleForm.name}>{addRule.isPending ? 'Creating…' : 'Create Rule'}</button>
          </div>
        </div>
      </Modal>

      <Modal open={showPutEvent} onClose={() => setShowPutEvent(false)} title={`Put Event — ${selectedBus?.name}`} size="lg">
        <div className="space-y-4">
          <div><label className="label">Event (JSON)</label><textarea className="input font-mono text-xs" rows={8} value={eventJson} onChange={e => setEventJson(e.target.value)} /></div>
          <button className="btn-primary w-full" onClick={handlePutEvent}>Send Event</button>
          {eventResult && (
            <div><p className="text-sm text-slate-500 mb-2">Response:</p><pre className="bg-slate-900 text-emerald-400 rounded-lg p-3 text-xs overflow-auto max-h-32">{eventResult}</pre></div>
          )}
          <div className="flex justify-end"><button className="btn-ghost" onClick={() => setShowPutEvent(false)}>Close</button></div>
        </div>
      </Modal>
    </div>
  )
}
