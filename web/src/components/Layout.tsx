import { Link, Outlet, useLocation } from 'react-router-dom'
import { cn } from '@/lib/utils'

const sections = [
  { label: 'Overview', links: [
    { to: '/', label: 'Dashboard', icon: '⊞' },
  ]},
  { label: 'Compute', links: [
    { to: '/compute', label: 'EC2 Instances', icon: '🖥' },
    { to: '/autoscaling', label: 'Auto Scaling', icon: '↔' },
  ]},
  { label: 'Storage', links: [
    { to: '/storage', label: 'S3 Storage', icon: '🗄' },
    { to: '/dynamodb', label: 'DynamoDB', icon: '⚡' },
  ]},
  { label: 'Networking', links: [
    { to: '/networking', label: 'VPC & Networks', icon: '🌐' },
    { to: '/loadbalancer', label: 'Load Balancers', icon: '⚖' },
    { to: '/dns', label: 'DNS Manager', icon: '🔗' },
  ]},
  { label: 'Serverless', links: [
    { to: '/lambda', label: 'Lambda', icon: '⚡' },
    { to: '/apigateway', label: 'API Gateway', icon: '</>' },
    { to: '/stepfunctions', label: 'Step Functions', icon: '→' },
    { to: '/eventbridge', label: 'EventBridge', icon: '⚡' },
    { to: '/sqs', label: 'SQS Queues', icon: '📬' },
    { to: '/sns', label: 'SNS Topics', icon: '🔔' },
  ]},
  { label: 'Databases', links: [
    { to: '/rds', label: 'RDS', icon: '🐘' },
    { to: '/elasticache', label: 'ElastiCache', icon: '⚡' },
  ]},
  { label: 'Containers', links: [
    { to: '/ecs', label: 'ECS Tasks', icon: '📦' },
  ]},
  { label: 'Security', links: [
    { to: '/iam', label: 'IAM', icon: '🔐' },
    { to: '/secrets', label: 'Secrets Manager', icon: '🔒' },
    { to: '/paramstore', label: 'Parameter Store', icon: '⚙' },
  ]},
  { label: 'IaC', links: [
    { to: '/cloudformation', label: 'CloudFormation', icon: '📋' },
  ]},
  { label: 'Observability', links: [
    { to: '/cloudwatch', label: 'CloudWatch', icon: '📊' },
    { to: '/cost', label: 'Cost Explorer', icon: '💰' },
    { to: '/activity', label: 'Activity Log', icon: '📜' },
  ]},
]

export default function Layout() {
  const { pathname } = useLocation()
  const isActive = (to: string) => to === '/' ? pathname === '/' : pathname.startsWith(to)

  return (
    <div className="flex h-screen overflow-hidden bg-slate-100">
      {/* Sidebar */}
      <aside className="w-56 flex-shrink-0 flex flex-col bg-[#151e2e] overflow-y-auto">
        {/* Logo */}
        <div className="px-4 py-5 border-b border-white/10">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 bg-orange-500 rounded-lg flex items-center justify-center">
              <svg className="w-4 h-4 text-white" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
                <path d="M3 15a4 4 0 004 4h9a5 5 0 10-.1-9.999 5.002 5.002 0 10-9.78 2.096A4.001 4.001 0 003 15z"/>
              </svg>
            </div>
            <div>
              <div className="text-white font-bold text-sm">LocalCloud</div>
              <div className="text-slate-500 text-xs">Console v2.0</div>
            </div>
          </div>
        </div>
        {/* Region */}
        <div className="px-4 py-2 border-b border-white/10">
          <span className="text-slate-400 text-xs">Region: </span>
          <span className="text-orange-400 text-xs font-medium">local-1 ▾</span>
        </div>
        {/* Nav */}
        <nav className="flex-1 px-2 py-3 space-y-4">
          {sections.map(s => (
            <div key={s.label}>
              <div className="px-3 py-1 text-[10px] font-semibold uppercase tracking-widest text-slate-500">{s.label}</div>
              {s.links.map(l => (
                <Link key={l.to} to={l.to}
                  className={cn(
                    'flex items-center gap-2 px-3 py-1.5 rounded-lg text-[13px] transition-colors',
                    isActive(l.to)
                      ? 'bg-orange-500/20 text-orange-400 font-medium'
                      : 'text-slate-400 hover:text-white hover:bg-white/5'
                  )}>
                  <span className="text-base leading-none">{l.icon}</span>
                  {l.label}
                </Link>
              ))}
            </div>
          ))}
        </nav>
        <div className="px-4 py-3 border-t border-white/10 text-[11px] text-slate-500">
          Go · React · SQLite
        </div>
      </aside>

      {/* Main */}
      <div className="flex-1 flex flex-col overflow-hidden">
        {/* Topbar */}
        <header className="bg-white border-b border-slate-200 px-6 py-3 flex items-center justify-between flex-shrink-0 shadow-sm">
          <div className="text-sm text-slate-500">LocalCloud Console</div>
          <div className="flex items-center gap-3">
            <span className="text-xs text-slate-400 bg-slate-100 px-3 py-1 rounded-full font-mono">local-1 · ubuntu@localcloud</span>
            <div className="w-8 h-8 bg-orange-500 rounded-full flex items-center justify-center text-white text-xs font-bold">P</div>
          </div>
        </header>
        {/* Page */}
        <main className="flex-1 overflow-y-auto p-6">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
