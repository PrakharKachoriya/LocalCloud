const BASE = ''

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const opts: RequestInit = {
    method,
    headers: { 'Content-Type': 'application/json' },
  }
  if (body !== undefined) opts.body = JSON.stringify(body)
  const res = await fetch(BASE + path, opts)
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || `HTTP ${res.status}`)
  }
  return res.json()
}

export const api = {
  get:    <T>(path: string) => request<T>('GET', path),
  post:   <T>(path: string, body?: unknown) => request<T>('POST', path, body),
  put:    <T>(path: string, body?: unknown) => request<T>('PUT', path, body),
  delete: <T>(path: string) => request<T>('DELETE', path),
}

// ── Typed API helpers ─────────────────────────────────────────────────────────

export const compute   = { list: () => api.get<Instance[]>('/api/instances'), launch: (b:any) => api.post('/api/instances', b), terminate: (id:string) => api.delete(`/api/instances/${id}/terminate`), start: (id:string) => api.post(`/api/instances/${id}/start`), stop: (id:string) => api.post(`/api/instances/${id}/stop`) }
export const storage   = { list: () => api.get<Bucket[]>('/api/buckets'), create: (b:any) => api.post('/api/buckets', b), del: (id:string) => api.delete(`/api/buckets/${id}`) }
export const lambda    = { list: () => api.get<LambdaFn[]>('/api/lambda/functions'), create: (b:any) => api.post('/api/lambda/functions', b), del: (id:string) => api.delete(`/api/lambda/functions/${id}`), invoke: (id:string) => api.post<{invocation_id:number}>(`/api/lambda/functions/${id}/invoke`, {}), pollInv: (id:number) => api.get<Invocation>(`/api/lambda/invocations/${id}`) }
export const sqsApi    = { list: () => api.get<SQSQueue[]>('/api/sqs/queues'), create: (b:any) => api.post('/api/sqs/queues', b), del: (id:string) => api.delete(`/api/sqs/queues/${id}`), send: (qid:string, body:string) => api.post(`/api/sqs/queues/${qid}/messages`, {body}), receive: (qid:string, n=1) => api.post<{messages:SQSMsg[]}>(`/api/sqs/queues/${qid}/receive`, {max_messages:n}), ack: (qid:string, receipt:string) => api.post('/api/sqs/messages/delete', {queue_id:qid, receipt_handle:receipt}) }
export const snsApi    = { list: () => api.get<SNSTopic[]>('/api/sns/topics'), create: (b:any) => api.post('/api/sns/topics', b), del: (id:string) => api.delete(`/api/sns/topics/${id}`), subscribe: (id:string, b:any) => api.post(`/api/sns/topics/${id}/subscribe`, b), publish: (id:string, b:any) => api.post(`/api/sns/topics/${id}/publish`, b) }
export const iam       = { users: () => api.get<IAMUser[]>('/api/iam/users'), roles: () => api.get<IAMRole[]>('/api/iam/roles'), policies: () => api.get<IAMPolicy[]>('/api/iam/policies'), createUser: (b:any) => api.post('/api/iam/users', b), createPolicy: (b:any) => api.post('/api/iam/policies', b), createRole: (b:any) => api.post('/api/iam/roles', b), attachPolicy: (b:any) => api.post('/api/iam/attach-policy', b), rotateKeys: (id:string) => api.post<{access_key_id:string,secret_access_key:string}>(`/api/iam/users/${id}/rotate-keys`) }
export const dynamodb  = { tables: () => api.get<DDBTable[]>('/api/dynamodb/tables'), create: (b:any) => api.post('/api/dynamodb/tables', b), del: (id:string) => api.delete(`/api/dynamodb/tables/${id}`), items: (tid:string) => api.get<{items:DDBItem[]}>(`/api/dynamodb/tables/${tid}/items`), put: (tid:string, item:any) => api.post(`/api/dynamodb/tables/${tid}/items`, {item}), query: (tid:string, b:any) => api.post<{items:DDBItem[],count:number}>(`/api/dynamodb/tables/${tid}/query`, b), scan: (tid:string, b:any) => api.post<{items:DDBItem[],count:number}>(`/api/dynamodb/tables/${tid}/scan`, b) }
export const sf        = { list: () => api.get<SFStateMachine[]>('/api/stepfunctions/state-machines'), create: (b:any) => api.post('/api/stepfunctions/state-machines', b), del: (id:string) => api.delete(`/api/stepfunctions/state-machines/${id}`), executions: (smId:string) => api.get<SFExecution[]>(`/api/stepfunctions/state-machines/${smId}/executions`), start: (smId:string, input:string) => api.post<{execution_id:string}>(`/api/stepfunctions/state-machines/${smId}/executions`, {input_json:input}), pollExec: (id:string) => api.get<SFExecution>(`/api/stepfunctions/executions/${id}`) }
export const cloudformation = { list: () => api.get<CFStack[]>('/api/cloudformation/stacks'), create: (b:any) => api.post('/api/cloudformation/stacks', b), del: (id:string) => api.delete(`/api/cloudformation/stacks/${id}`), describe: (id:string) => api.get<{stack:CFStack,resources:CFResource[]}>(`/api/cloudformation/stacks/${id}`) }
export const paramStore = { list: () => api.get<SSMParam[]>('/api/paramstore/parameters'), put: (b:any) => api.post('/api/paramstore/parameters', b), get: (name:string) => api.get<SSMParam>(`/api/paramstore/value/${name.replace(/^\//,'')}`), del: (name:string) => api.delete(`/api/paramstore/parameters/${name.replace(/^\//,'')}`) }
export const eventbridge = { buses: () => api.get<EventBus[]>('/api/eventbridge/buses'), create: (b:any) => api.post('/api/eventbridge/buses', b), createRule: (busId:string, b:any) => api.post(`/api/eventbridge/buses/${busId}/rules`, b), addTarget: (ruleId:string, b:any) => api.post(`/api/eventbridge/rules/${ruleId}/targets`, b), putEvent: (busId:string, b:any) => api.post(`/api/eventbridge/buses/${busId}/events`, b) }
export const ecs       = { clusters: () => api.get<ECSCluster[]>('/api/ecs/clusters'), taskDefs: () => api.get<ECSTaskDef[]>('/api/ecs/task-definitions'), createCluster: (b:any) => api.post('/api/ecs/clusters', b), registerTaskDef: (b:any) => api.post('/api/ecs/task-definitions', b), runTask: (cid:string, b:any) => api.post(`/api/ecs/clusters/${cid}/run-task`, b), tasks: (cid:string) => api.get<ECSTask[]>(`/api/ecs/clusters/${cid}/tasks`), stopTask: (id:string) => api.post(`/api/ecs/tasks/${id}/stop`, {}) }
export const elasticache = { list: () => api.get<CacheCluster[]>('/api/elasticache/clusters'), create: (b:any) => api.post('/api/elasticache/clusters', b), del: (id:string) => api.delete(`/api/elasticache/clusters/${id}`) }
export const apigw     = { list: () => api.get<APIGateway[]>('/api/apigateway/gateways'), create: (b:any) => api.post('/api/apigateway/gateways', b), del: (id:string) => api.delete(`/api/apigateway/gateways/${id}`), routes: (id:string) => api.get<APIRoute[]>(`/api/apigateway/gateways/${id}/routes`), addRoute: (id:string, b:any) => api.post(`/api/apigateway/gateways/${id}/routes`, b) }
export const networking = { vpcs: () => api.get<VPC[]>('/api/vpcs'), sgs: () => api.get<SG[]>('/api/security-groups') }
export const cost      = { breakdown: () => api.get<CostData>('/api/cost/breakdown') }
export const dashboard = { metrics: () => api.get<HostMetrics>('/api/host-metrics'), activity: () => api.get<ActivityLog[]>('/api/activity') }

// ── Types ─────────────────────────────────────────────────────────────────────

export interface Instance    { id:string; name:string; instance_type:string; image:string; status:string; public_ip:string; private_ip:string; created_at:string }
export interface Bucket      { id:string; name:string; region:string; is_public:boolean; created_at:string }
export interface LambdaFn    { id:string; name:string; runtime:string; status:string; invocation_count:number; timeout:number; memory_mb:number; description:string }
export interface Invocation  { id:number; status:string; logs:string; duration_ms:number; exit_code:number|null }
export interface SQSQueue    { id:string; name:string; visibility_timeout:number; message_retention:number; created_at:string }
export interface SQSMsg      { message_id:string; body:string; receipt_handle:string; receive_count:number }
export interface SNSTopic    { id:string; name:string; display_name:string; created_at:string }
export interface IAMUser     { id:string; username:string; email:string; access_key_id:string; status:string }
export interface IAMRole     { id:string; name:string; description:string }
export interface IAMPolicy   { id:string; name:string; description:string }
export interface DDBTable    { id:string; name:string; partition_key:string; sort_key:string; status:string; item_count:number; billing_mode:string }
export interface DDBItem     { id:number; pk:string; sk:string; attributes:Record<string,unknown> }
export interface SFStateMachine { id:string; name:string; status:string; created_at:string }
export interface SFExecution { id:string; status:string; current_state:string; output_json:string; execution_log:string; started_at:string; stopped_at:string }
export interface CFStack     { id:string; name:string; status:string; parameters:Record<string,string>; outputs:Record<string,string>; created_at:string }
export interface CFResource  { id:number; logical_id:string; resource_type:string; physical_id:string; status:string }
export interface SSMParam    { id:string; name:string; param_type:string; value:string; version:number; updated_at:string }
export interface EventBus    { id:string; name:string; created_at:string }
export interface EventRule   { id:string; name:string; state:string; rule_type:string; schedule_expression:string; event_pattern:string; last_fired_at:string }
export interface ECSCluster  { id:string; name:string; status:string }
export interface ECSTaskDef  { id:string; family:string; revision:number; image:string; cpu:string; memory:string; status:string }
export interface ECSTask     { task_id:string; family:string; status:string; started_at:string; stopped_at:string; stop_code:string }
export interface CacheCluster { id:string; name:string; engine:string; status:string; endpoint:string; node_type:string }
export interface APIGateway  { id:string; name:string; stage:string; route_count:number; created_at:string }
export interface APIRoute    { id:string; method:string; path:string; integration_type:string; integration_target:string }
export interface VPC         { id:string; name:string; cidr_block:string; status:string }
export interface SG          { id:string; name:string; description:string }
export interface CostData    { grand_total:number; monthly_estimate:number; breakdown:Record<string,{total:number;color:string;resources:any[]}> }
export interface HostMetrics { cpu_pct:number; cpu_history:number[]; mem_pct:number; mem_used:number; mem_total:number; disk_pct:number; disk_used:number; disk_total:number }
export interface ActivityLog { id:number; service:string; action:string; resource_name:string; status:string; message:string; created_at:string }
export interface RDS         { id:string; name:string; engine:string; instance_class:string; status:string; endpoint:string }
