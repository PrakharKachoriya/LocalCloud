import { useQuery } from '@tanstack/react-query'
import { networking } from '@/api/client'
import type { VPC, SG } from '@/api/client'
import { PageHeader } from '@/components/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Table, Tr } from '@/components/ui/Table'
import { Spinner } from '@/components/ui/Spinner'
import { shortId } from '@/lib/utils'

export default function Networking() {
  const { data: vpcs = [], isLoading: vpcsLoading } = useQuery({ queryKey: ['vpcs'], queryFn: networking.vpcs })
  const { data: sgs = [], isLoading: sgsLoading } = useQuery({ queryKey: ['sgs'], queryFn: networking.sgs })

  return (
    <div>
      <PageHeader title="Networking" subtitle="VPCs and Security Groups" />

      <div className="mb-8">
        <h2 className="text-lg font-semibold text-slate-700 mb-3">Virtual Private Clouds (VPCs)</h2>
        {vpcsLoading ? <div className="flex justify-center py-10"><Spinner /></div> : (
          <div className="card p-0">
            <Table headers={['VPC ID', 'Name', 'CIDR Block', 'Status']}>
              {vpcs.length > 0 ? vpcs.map((v: VPC) => (
                <Tr key={v.id}>
                  <td className="td font-mono text-xs text-slate-500">{shortId(v.id)}</td>
                  <td className="td font-medium text-slate-800">{v.name}</td>
                  <td className="td font-mono text-sm">{v.cidr_block}</td>
                  <td className="td"><Badge status={v.status} /></td>
                </Tr>
              )) : (
                <Tr><td className="td text-center text-slate-400 py-8" colSpan={4 as any}>No VPCs found</td></Tr>
              )}
            </Table>
          </div>
        )}
      </div>

      <div>
        <h2 className="text-lg font-semibold text-slate-700 mb-3">Security Groups</h2>
        {sgsLoading ? <div className="flex justify-center py-10"><Spinner /></div> : (
          <div className="card p-0">
            <Table headers={['SG ID', 'Name', 'Description']}>
              {sgs.length > 0 ? sgs.map((sg: SG) => (
                <Tr key={sg.id}>
                  <td className="td font-mono text-xs text-slate-500">{shortId(sg.id)}</td>
                  <td className="td font-medium text-slate-800">{sg.name}</td>
                  <td className="td text-sm text-slate-500">{sg.description}</td>
                </Tr>
              )) : (
                <Tr><td className="td text-center text-slate-400 py-8" colSpan={3 as any}>No security groups found</td></Tr>
              )}
            </Table>
          </div>
        )}
      </div>
    </div>
  )
}
