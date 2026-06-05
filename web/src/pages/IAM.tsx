import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { iam } from '@/api/client'
import type { IAMUser, IAMRole, IAMPolicy } from '@/api/client'
import { PageHeader } from '@/components/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Modal } from '@/components/ui/Modal'
import { Table, Tr } from '@/components/ui/Table'
import { Empty } from '@/components/ui/Empty'
import { Spinner } from '@/components/ui/Spinner'
import { fmtDate } from '@/lib/utils'

type Tab = 'users' | 'roles' | 'policies'

const DEFAULT_POLICY = JSON.stringify({ Version: '2012-10-17', Statement: [{ Effect: 'Allow', Action: ['s3:GetObject'], Resource: '*' }] }, null, 2)
const DEFAULT_ASSUME = JSON.stringify({ Version: '2012-10-17', Statement: [{ Effect: 'Allow', Principal: { Service: 'ec2.amazonaws.com' }, Action: 'sts:AssumeRole' }] }, null, 2)

export default function IAM() {
  const qc = useQueryClient()
  const [tab, setTab] = useState<Tab>('users')
  const [showCreateUser, setShowCreateUser] = useState(false)
  const [showCreateRole, setShowCreateRole] = useState(false)
  const [showCreatePolicy, setShowCreatePolicy] = useState(false)
  const [showAttach, setShowAttach] = useState<IAMUser | null>(null)
  const [showKeys, setShowKeys] = useState<{ access_key_id: string; secret_access_key: string } | null>(null)
  const [userForm, setUserForm] = useState({ username: '', email: '' })
  const [roleForm, setRoleForm] = useState({ name: '', description: '', assume_role_policy: DEFAULT_ASSUME })
  const [policyForm, setPolicyForm] = useState({ name: '', description: '', policy_document: DEFAULT_POLICY })
  const [attachForm, setAttachForm] = useState({ policy_id: '' })
  const [toast, setToast] = useState<{ msg: string; type: 'success' | 'error' } | null>(null)

  const showToast = (msg: string, type: 'success' | 'error' = 'success') => {
    setToast({ msg, type }); setTimeout(() => setToast(null), 3000)
  }

  const { data: users = [], isLoading: usersLoading } = useQuery({ queryKey: ['iam-users'], queryFn: iam.users })
  const { data: roles = [], isLoading: rolesLoading } = useQuery({ queryKey: ['iam-roles'], queryFn: iam.roles })
  const { data: policies = [], isLoading: policiesLoading } = useQuery({ queryKey: ['iam-policies'], queryFn: iam.policies })

  const createUser = useMutation({
    mutationFn: () => iam.createUser(userForm),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['iam-users'] }); setShowCreateUser(false); setUserForm({ username: '', email: '' }); showToast('User created') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const createRole = useMutation({
    mutationFn: () => iam.createRole(roleForm),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['iam-roles'] }); setShowCreateRole(false); showToast('Role created') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const createPolicy = useMutation({
    mutationFn: () => iam.createPolicy(policyForm),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['iam-policies'] }); setShowCreatePolicy(false); showToast('Policy created') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const attachPolicy = useMutation({
    mutationFn: () => iam.attachPolicy({ user_id: showAttach!.id, policy_id: attachForm.policy_id }),
    onSuccess: () => { setShowAttach(null); showToast('Policy attached') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const rotateKeys = useMutation({
    mutationFn: (id: string) => iam.rotateKeys(id),
    onSuccess: (data) => { setShowKeys(data); showToast('Keys rotated') },
    onError: (e: any) => showToast(e.message, 'error'),
  })

  const tabCls = (t: Tab) => `px-4 py-2 text-sm font-medium rounded-lg transition-colors ${tab === t ? 'bg-white shadow text-slate-800' : 'text-slate-500 hover:text-slate-700'}`

  return (
    <div>
      {toast && <div className={`fixed top-4 right-4 z-50 px-4 py-2 rounded-lg text-white text-sm ${toast.type === 'error' ? 'bg-red-500' : 'bg-emerald-500'}`}>{toast.msg}</div>}
      <PageHeader title="IAM" subtitle="Users, Roles & Policies" action={
        <button className="btn-primary" onClick={() => tab === 'users' ? setShowCreateUser(true) : tab === 'roles' ? setShowCreateRole(true) : setShowCreatePolicy(true)}>
          + Create {tab === 'users' ? 'User' : tab === 'roles' ? 'Role' : 'Policy'}
        </button>
      } />

      <div className="flex gap-1 bg-slate-100 p-1 rounded-xl w-fit mb-6">
        <button className={tabCls('users')} onClick={() => setTab('users')}>Users</button>
        <button className={tabCls('roles')} onClick={() => setTab('roles')}>Roles</button>
        <button className={tabCls('policies')} onClick={() => setTab('policies')}>Policies</button>
      </div>

      {tab === 'users' && (
        usersLoading ? <Spinner /> : users.length === 0 ? (
          <Empty icon="👤" title="No users" subtitle="Create your first IAM user" action={<button className="btn-primary" onClick={() => setShowCreateUser(true)}>Create User</button>} />
        ) : (
          <div className="card p-0">
            <Table headers={['Username', 'Email', 'Access Key ID', 'Status', 'Actions']}>
              {users.map((u: IAMUser) => (
                <Tr key={u.id}>
                  <td className="td font-medium text-slate-800">{u.username}</td>
                  <td className="td text-sm text-slate-500">{u.email || '—'}</td>
                  <td className="td font-mono text-xs text-slate-500">{u.access_key_id || '—'}</td>
                  <td className="td"><Badge status={u.status} /></td>
                  <td className="td">
                    <div className="flex gap-1 flex-wrap">
                      <button className="btn-xs bg-blue-50 text-blue-700 hover:bg-blue-100" onClick={() => { setShowAttach(u); setAttachForm({ policy_id: '' }) }}>Attach Policy</button>
                      <button className="btn-xs bg-amber-50 text-amber-700 hover:bg-amber-100" onClick={() => { if (confirm('Rotate access keys?')) rotateKeys.mutate(u.id) }}>Rotate Keys</button>
                    </div>
                  </td>
                </Tr>
              ))}
            </Table>
          </div>
        )
      )}

      {tab === 'roles' && (
        rolesLoading ? <Spinner /> : roles.length === 0 ? (
          <Empty icon="🎭" title="No roles" subtitle="Create your first IAM role" action={<button className="btn-primary" onClick={() => setShowCreateRole(true)}>Create Role</button>} />
        ) : (
          <div className="card p-0">
            <Table headers={['Name', 'Description']}>
              {roles.map((r: IAMRole) => (
                <Tr key={r.id}>
                  <td className="td font-medium text-slate-800">{r.name}</td>
                  <td className="td text-sm text-slate-500">{r.description || '—'}</td>
                </Tr>
              ))}
            </Table>
          </div>
        )
      )}

      {tab === 'policies' && (
        policiesLoading ? <Spinner /> : policies.length === 0 ? (
          <Empty icon="📋" title="No policies" subtitle="Create your first IAM policy" action={<button className="btn-primary" onClick={() => setShowCreatePolicy(true)}>Create Policy</button>} />
        ) : (
          <div className="card p-0">
            <Table headers={['Name', 'Description']}>
              {policies.map((p: IAMPolicy) => (
                <Tr key={p.id}>
                  <td className="td font-medium text-slate-800">{p.name}</td>
                  <td className="td text-sm text-slate-500">{p.description || '—'}</td>
                </Tr>
              ))}
            </Table>
          </div>
        )
      )}

      <Modal open={showCreateUser} onClose={() => setShowCreateUser(false)} title="Create IAM User">
        <div className="space-y-4">
          <div><label className="label">Username</label><input className="input" placeholder="john.doe" value={userForm.username} onChange={e => setUserForm(p => ({ ...p, username: e.target.value }))} /></div>
          <div><label className="label">Email (optional)</label><input type="email" className="input" placeholder="john@example.com" value={userForm.email} onChange={e => setUserForm(p => ({ ...p, email: e.target.value }))} /></div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setShowCreateUser(false)}>Cancel</button>
            <button className="btn-primary" onClick={() => createUser.mutate()} disabled={createUser.isPending || !userForm.username}>{createUser.isPending ? 'Creating…' : 'Create'}</button>
          </div>
        </div>
      </Modal>

      <Modal open={showCreateRole} onClose={() => setShowCreateRole(false)} title="Create IAM Role" size="lg">
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div><label className="label">Role Name</label><input className="input" placeholder="MyRole" value={roleForm.name} onChange={e => setRoleForm(p => ({ ...p, name: e.target.value }))} /></div>
            <div><label className="label">Description</label><input className="input" placeholder="Optional description" value={roleForm.description} onChange={e => setRoleForm(p => ({ ...p, description: e.target.value }))} /></div>
          </div>
          <div><label className="label">Assume Role Policy (JSON)</label><textarea className="input font-mono text-xs" rows={8} value={roleForm.assume_role_policy} onChange={e => setRoleForm(p => ({ ...p, assume_role_policy: e.target.value }))} /></div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setShowCreateRole(false)}>Cancel</button>
            <button className="btn-primary" onClick={() => createRole.mutate()} disabled={createRole.isPending || !roleForm.name}>{createRole.isPending ? 'Creating…' : 'Create'}</button>
          </div>
        </div>
      </Modal>

      <Modal open={showCreatePolicy} onClose={() => setShowCreatePolicy(false)} title="Create IAM Policy" size="lg">
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div><label className="label">Policy Name</label><input className="input" placeholder="MyPolicy" value={policyForm.name} onChange={e => setPolicyForm(p => ({ ...p, name: e.target.value }))} /></div>
            <div><label className="label">Description</label><input className="input" placeholder="Optional description" value={policyForm.description} onChange={e => setPolicyForm(p => ({ ...p, description: e.target.value }))} /></div>
          </div>
          <div><label className="label">Policy Document (JSON)</label><textarea className="input font-mono text-xs" rows={8} value={policyForm.policy_document} onChange={e => setPolicyForm(p => ({ ...p, policy_document: e.target.value }))} /></div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setShowCreatePolicy(false)}>Cancel</button>
            <button className="btn-primary" onClick={() => createPolicy.mutate()} disabled={createPolicy.isPending || !policyForm.name}>{createPolicy.isPending ? 'Creating…' : 'Create'}</button>
          </div>
        </div>
      </Modal>

      <Modal open={!!showAttach} onClose={() => setShowAttach(null)} title={`Attach Policy — ${showAttach?.username}`}>
        <div className="space-y-4">
          <div>
            <label className="label">Select Policy</label>
            <select className="input" value={attachForm.policy_id} onChange={e => setAttachForm({ policy_id: e.target.value })}>
              <option value="">— select policy —</option>
              {policies.map((p: IAMPolicy) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button className="btn-ghost" onClick={() => setShowAttach(null)}>Cancel</button>
            <button className="btn-primary" onClick={() => attachPolicy.mutate()} disabled={attachPolicy.isPending || !attachForm.policy_id}>{attachPolicy.isPending ? 'Attaching…' : 'Attach'}</button>
          </div>
        </div>
      </Modal>

      <Modal open={!!showKeys} onClose={() => setShowKeys(null)} title="New Access Keys" size="sm">
        <div className="space-y-3">
          <p className="text-sm text-amber-600 bg-amber-50 rounded-lg p-3">Save these credentials — the secret key will not be shown again.</p>
          <div><label className="label">Access Key ID</label><input readOnly className="input font-mono text-sm" value={showKeys?.access_key_id ?? ''} /></div>
          <div><label className="label">Secret Access Key</label><input readOnly className="input font-mono text-sm" value={showKeys?.secret_access_key ?? ''} /></div>
          <div className="flex justify-end pt-2"><button className="btn-primary" onClick={() => setShowKeys(null)}>Done</button></div>
        </div>
      </Modal>
    </div>
  )
}
