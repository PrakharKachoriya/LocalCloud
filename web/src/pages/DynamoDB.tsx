import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { dynamodb } from '@/api/client'
import type { DDBTable, DDBItem } from '@/api/client'
import { PageHeader } from '@/components/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Modal } from '@/components/ui/Modal'
import { Table, Tr } from '@/components/ui/Table'
import { Empty } from '@/components/ui/Empty'
import { Spinner } from '@/components/ui/Spinner'
import { fmtDate, shortId } from '@/lib/utils'

const DEFAULT_ITEM = JSON.stringify({ pk: 'USER#001', sk: 'PROFILE', name: 'Alice', age: 30 }, null, 2)

export default function DynamoDB() {
  const qc = useQueryClient()
  const [showCreate, setShowCreate] = useState(false)
  const [selectedTable, setSelectedTable] = useState<DDBTable | null>(null)
  const [showPutItem, setShowPutItem] = useState(false)
  const [showQuery, setShowQuery] = useState(false)
  const [showScan, setShowScan] = useState(false)
  const [tableForm, setTableForm] = useState({ name: '', partition_key: 'pk', sort_key: '' })
  const [itemJson, setItemJson] = useState(DEFAULT_ITEM)
  const [queryForm, setQueryForm] = useState({ key_condition: '' })
  const [queryResult, setQueryResult] = useState<{ items: DDBItem[]; count: number } | null>(null)
  const [scanResult, setScanResult] = useState<{ items: DDBItem[]; count: number } | null>(null)
  const [toast, setToast] = useState<{ msg: string; type: 'success' | 'error' } | null>(null)

  const showToast = (msg: string, type: 'success' | 'error' = 'success') => {
    setToast({ msg, type }); setTimeout(() => setToast(null), 3000)
  }

  const { data: tables = [], isLoading } = useQuery({ queryKey: ['ddb-tables'], queryFn: dynamodb.tables })
  const { data: itemsData } = useQuery({
    queryKey: ['ddb-items', selectedTable?.id],
    queryFn: () => dynamodb.items(selectedTable!.id),
    enabled: !!selectedTable,
  })

  const create = useMutation({
    mutationFn: () => dynamodb.create(tableForm),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['ddb-tables'] }); setShowCreate(false); setTableForm({ name: '', partition_key: 'pk', sort_key: '' }); showToast('Table created') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const del = useMutation({
    mutationFn: (id: string) => dynamodb.del(id),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['ddb-tables'] }); if (selectedTable?.id === del.variables) setSelectedTable(null); showToast('Table deleted') },
  })

  const putItem = useMutation({
    mutationFn: () => dynamodb.put(selectedTable!.id, JSON.parse(itemJson)),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['ddb-items', selectedTable?.id] }); setShowPutItem(false); showToast('Item saved') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  async function handleQuery() {
    try {
      const r = await dynamodb.query(selectedTable!.id, { key_condition: queryForm.key_condition })
      setQueryResult(r)
    } catch (e: any) { showToast(e.message, 'error') }
  }

  async function handleScan() {
    try {
      const r = await dynamodb.scan(selectedTable!.id, {})
      setScanResult(r)
    } catch (e: any) { showToast(e.message, 'error') }
  }

  const items = itemsData?.items ?? []

  return (
    <div>
      {toast && <div className={`fixed top-4 right-4 z-50 px-4 py-2 rounded-lg text-white text-sm ${toast.type === 'error' ? 'bg-red-500' : 'bg-emerald-500'}`}>{toast.msg}</div>}
      <PageHeader title="DynamoDB" subtitle={`${tables.length} table${tables.length !== 1 ? 's' : ''}`}
        action={<button className="btn-primary" onClick={() => setShowCreate(true)}>+ Create Table</button>} />

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div>
          <h2 className="text-sm font-semibold text-slate-500 uppercase tracking-wide mb-3">Tables</h2>
          {isLoading ? <Spinner /> : tables.length === 0 ? (
            <Empty icon="🗃️" title="No tables" subtitle="Create a DynamoDB table" action={<button className="btn-primary text-sm" onClick={() => setShowCreate(true)}>Create Table</button>} />
          ) : (
            <div className="space-y-2">
              {tables.map((t: DDBTable) => (
                <div key={t.id} onClick={() => setSelectedTable(t)}
                  className={`card cursor-pointer transition-all ${selectedTable?.id === t.id ? 'ring-2 ring-blue-500' : 'hover:shadow-md'}`}>
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-slate-800">{t.name}</span>
                    <Badge status={t.status} />
                  </div>
                  <p className="text-xs text-slate-400 mt-1">PK: {t.partition_key}{t.sort_key ? ` · SK: ${t.sort_key}` : ''}</p>
                  <p className="text-xs text-slate-400">{t.item_count} items</p>
                  <button className="mt-2 btn-xs bg-red-50 text-red-700 hover:bg-red-100" onClick={e => { e.stopPropagation(); if (confirm('Delete table?')) del.mutate(t.id) }}>Delete</button>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="md:col-span-2">
          {selectedTable ? (
            <>
              <div className="flex items-center justify-between mb-3 flex-wrap gap-2">
                <h2 className="text-sm font-semibold text-slate-500 uppercase tracking-wide">Items — {selectedTable.name}</h2>
                <div className="flex gap-2">
                  <button className="btn-xs bg-blue-50 text-blue-700 hover:bg-blue-100" onClick={() => { setShowQuery(true); setQueryResult(null) }}>Query</button>
                  <button className="btn-xs bg-violet-50 text-violet-700 hover:bg-violet-100" onClick={() => { handleScan(); setShowScan(true) }}>Scan</button>
                  <button className="btn-primary text-sm" onClick={() => setShowPutItem(true)}>+ Put Item</button>
                </div>
              </div>
              <div className="card p-0">
                <Table headers={['PK', 'SK', 'Attributes']}>
                  {items.length > 0 ? items.slice(0, 50).map((item: DDBItem) => (
                    <Tr key={item.id}>
                      <td className="td font-mono text-xs text-slate-700">{item.pk}</td>
                      <td className="td font-mono text-xs text-slate-500">{item.sk || '—'}</td>
                      <td className="td text-xs text-slate-400 max-w-xs truncate">{JSON.stringify(item.attributes)}</td>
                    </Tr>
                  )) : (
                    <Tr><td className="td text-center text-slate-400 py-8" colSpan={3 as any}>No items — use Put Item to add data</td></Tr>
                  )}
                </Table>
              </div>
            </>
          ) : (
            <div className="flex items-center justify-center h-48 text-slate-400 text-sm bg-slate-50 rounded-xl border border-slate-100">
              Select a table to browse items
            </div>
          )}
        </div>
      </div>

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Create Table">
        <div className="space-y-4">
          <div><label className="label">Table Name</label><input className="input" placeholder="my-table" value={tableForm.name} onChange={e => setTableForm(p => ({ ...p, name: e.target.value }))} /></div>
          <div><label className="label">Partition Key</label><input className="input font-mono" placeholder="pk" value={tableForm.partition_key} onChange={e => setTableForm(p => ({ ...p, partition_key: e.target.value }))} /></div>
          <div><label className="label">Sort Key (optional)</label><input className="input font-mono" placeholder="sk" value={tableForm.sort_key} onChange={e => setTableForm(p => ({ ...p, sort_key: e.target.value }))} /></div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setShowCreate(false)}>Cancel</button>
            <button className="btn-primary" onClick={() => create.mutate()} disabled={create.isPending || !tableForm.name || !tableForm.partition_key}>
              {create.isPending ? 'Creating…' : 'Create Table'}
            </button>
          </div>
        </div>
      </Modal>

      <Modal open={showPutItem} onClose={() => setShowPutItem(false)} title={`Put Item — ${selectedTable?.name}`} size="lg">
        <div className="space-y-4">
          <div>
            <label className="label">Item (JSON)</label>
            <textarea className="input font-mono text-xs" rows={10} value={itemJson} onChange={e => setItemJson(e.target.value)} />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setShowPutItem(false)}>Cancel</button>
            <button className="btn-primary" onClick={() => putItem.mutate()} disabled={putItem.isPending}>
              {putItem.isPending ? 'Saving…' : 'Put Item'}
            </button>
          </div>
        </div>
      </Modal>

      <Modal open={showQuery} onClose={() => setShowQuery(false)} title={`Query — ${selectedTable?.name}`} size="lg">
        <div className="space-y-4">
          <div>
            <label className="label">Key Condition Expression</label>
            <input className="input font-mono" placeholder='pk = "USER#001"' value={queryForm.key_condition} onChange={e => setQueryForm({ key_condition: e.target.value })} />
          </div>
          <button className="btn-primary w-full" onClick={handleQuery}>Run Query</button>
          {queryResult && (
            <div>
              <p className="text-sm text-slate-500 mb-2">{queryResult.count} item{queryResult.count !== 1 ? 's' : ''} found</p>
              <pre className="bg-slate-900 text-emerald-400 rounded-lg p-3 text-xs overflow-auto max-h-48">{JSON.stringify(queryResult.items, null, 2)}</pre>
            </div>
          )}
          <div className="flex justify-end">
            <button className="btn-ghost" onClick={() => setShowQuery(false)}>Close</button>
          </div>
        </div>
      </Modal>

      <Modal open={showScan} onClose={() => setShowScan(false)} title={`Scan — ${selectedTable?.name}`} size="lg">
        {scanResult ? (
          <div className="space-y-3">
            <p className="text-sm text-slate-500">{scanResult.count} item{scanResult.count !== 1 ? 's' : ''} scanned</p>
            <pre className="bg-slate-900 text-emerald-400 rounded-lg p-3 text-xs overflow-auto max-h-64">{JSON.stringify(scanResult.items, null, 2)}</pre>
          </div>
        ) : <Spinner />}
        <div className="flex justify-end mt-4"><button className="btn-ghost" onClick={() => setShowScan(false)}>Close</button></div>
      </Modal>
    </div>
  )
}
