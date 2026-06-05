import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '@/api/client'
import { PageHeader } from '@/components/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Modal } from '@/components/ui/Modal'
import { Table, Tr } from '@/components/ui/Table'
import { Empty } from '@/components/ui/Empty'
import { Spinner } from '@/components/ui/Spinner'
import { fmtDate, shortId } from '@/lib/utils'

interface DNSZone { id: string; name: string; type: string; record_count: number; created_at: string }
interface DNSRecord { id: string; zone_id: string; name: string; record_type: string; value: string; ttl: number }

export default function DNS() {
  const qc = useQueryClient()
  const [selectedZone, setSelectedZone] = useState<DNSZone | null>(null)
  const [showCreateZone, setShowCreateZone] = useState(false)
  const [showCreateRecord, setShowCreateRecord] = useState(false)
  const [zoneForm, setZoneForm] = useState({ name: '', type: 'public' })
  const [recordForm, setRecordForm] = useState({ name: '', record_type: 'A', value: '', ttl: 300 })
  const [toast, setToast] = useState<{ msg: string; type: 'success' | 'error' } | null>(null)

  const showToast = (msg: string, type: 'success' | 'error' = 'success') => {
    setToast({ msg, type }); setTimeout(() => setToast(null), 3000)
  }

  const { data: zones = [], isLoading } = useQuery({ queryKey: ['dns-zones'], queryFn: () => api.get<DNSZone[]>('/api/dns/zones') })
  const { data: records = [] } = useQuery({
    queryKey: ['dns-records', selectedZone?.id],
    queryFn: () => api.get<DNSRecord[]>(`/api/dns/zones/${selectedZone!.id}/records`),
    enabled: !!selectedZone,
  })

  const createZone = useMutation({
    mutationFn: () => api.post('/api/dns/zones', zoneForm),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['dns-zones'] }); setShowCreateZone(false); setZoneForm({ name: '', type: 'public' }); showToast('Zone created') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const createRecord = useMutation({
    mutationFn: () => api.post(`/api/dns/zones/${selectedZone!.id}/records`, recordForm),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['dns-records', selectedZone?.id] }); setShowCreateRecord(false); setRecordForm({ name: '', record_type: 'A', value: '', ttl: 300 }); showToast('Record created') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  return (
    <div>
      {toast && <div className={`fixed top-4 right-4 z-50 px-4 py-2 rounded-lg text-white text-sm ${toast.type === 'error' ? 'bg-red-500' : 'bg-emerald-500'}`}>{toast.msg}</div>}
      <PageHeader title="DNS" subtitle="Hosted zones and records"
        action={<button className="btn-primary" onClick={() => setShowCreateZone(true)}>+ Create Zone</button>} />

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div>
          <h2 className="text-sm font-semibold text-slate-500 uppercase tracking-wide mb-3">Zones</h2>
          {isLoading ? <Spinner /> : zones.length === 0 ? (
            <Empty icon="🌐" title="No zones" subtitle="Create a hosted zone" action={<button className="btn-primary text-sm" onClick={() => setShowCreateZone(true)}>Create Zone</button>} />
          ) : (
            <div className="space-y-2">
              {zones.map((z: DNSZone) => (
                <div key={z.id} onClick={() => setSelectedZone(z)}
                  className={`card cursor-pointer transition-all ${selectedZone?.id === z.id ? 'ring-2 ring-blue-500' : 'hover:shadow-md'}`}>
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-slate-800">{z.name}</span>
                    <Badge status={z.type}>{z.type}</Badge>
                  </div>
                  <p className="text-xs text-slate-400 mt-1">{z.record_count} records · {fmtDate(z.created_at)}</p>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="md:col-span-2">
          {selectedZone ? (
            <>
              <div className="flex items-center justify-between mb-3">
                <h2 className="text-sm font-semibold text-slate-500 uppercase tracking-wide">Records — {selectedZone.name}</h2>
                <button className="btn-primary text-sm" onClick={() => setShowCreateRecord(true)}>+ Add Record</button>
              </div>
              <div className="card p-0">
                <Table headers={['Name', 'Type', 'Value', 'TTL']}>
                  {records.length > 0 ? records.map((r: DNSRecord) => (
                    <Tr key={r.id}>
                      <td className="td font-mono text-sm">{r.name}</td>
                      <td className="td"><Badge status="active">{r.record_type}</Badge></td>
                      <td className="td text-sm text-slate-600">{r.value}</td>
                      <td className="td text-sm text-slate-400">{r.ttl}s</td>
                    </Tr>
                  )) : (
                    <Tr><td className="td text-center text-slate-400 py-8" colSpan={4 as any}>No records — add your first record</td></Tr>
                  )}
                </Table>
              </div>
            </>
          ) : (
            <div className="flex items-center justify-center h-48 text-slate-400 text-sm bg-slate-50 rounded-xl border border-slate-100">
              Select a zone to view its records
            </div>
          )}
        </div>
      </div>

      <Modal open={showCreateZone} onClose={() => setShowCreateZone(false)} title="Create Hosted Zone">
        <div className="space-y-4">
          <div>
            <label className="label">Domain Name</label>
            <input className="input" placeholder="example.com" value={zoneForm.name} onChange={e => setZoneForm(p => ({ ...p, name: e.target.value }))} />
          </div>
          <div>
            <label className="label">Type</label>
            <select className="input" value={zoneForm.type} onChange={e => setZoneForm(p => ({ ...p, type: e.target.value }))}>
              <option value="public">Public</option>
              <option value="private">Private</option>
            </select>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setShowCreateZone(false)}>Cancel</button>
            <button className="btn-primary" onClick={() => createZone.mutate()} disabled={createZone.isPending || !zoneForm.name}>
              {createZone.isPending ? 'Creating…' : 'Create'}
            </button>
          </div>
        </div>
      </Modal>

      <Modal open={showCreateRecord} onClose={() => setShowCreateRecord(false)} title="Add DNS Record">
        <div className="space-y-4">
          <div>
            <label className="label">Name</label>
            <input className="input" placeholder="www" value={recordForm.name} onChange={e => setRecordForm(p => ({ ...p, name: e.target.value }))} />
          </div>
          <div>
            <label className="label">Type</label>
            <select className="input" value={recordForm.record_type} onChange={e => setRecordForm(p => ({ ...p, record_type: e.target.value }))}>
              {['A', 'AAAA', 'CNAME', 'MX', 'TXT', 'NS', 'PTR'].map(t => <option key={t}>{t}</option>)}
            </select>
          </div>
          <div>
            <label className="label">Value</label>
            <input className="input" placeholder="192.168.1.1" value={recordForm.value} onChange={e => setRecordForm(p => ({ ...p, value: e.target.value }))} />
          </div>
          <div>
            <label className="label">TTL (seconds)</label>
            <input type="number" className="input" value={recordForm.ttl} onChange={e => setRecordForm(p => ({ ...p, ttl: +e.target.value }))} />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setShowCreateRecord(false)}>Cancel</button>
            <button className="btn-primary" onClick={() => createRecord.mutate()} disabled={createRecord.isPending || !recordForm.name || !recordForm.value}>
              {createRecord.isPending ? 'Adding…' : 'Add Record'}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  )
}
