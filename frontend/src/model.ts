export type Page = 'overview' | 'playground' | 'workflow' | 'advisor' | 'research' | 'inspector'
export type Method = 'B0' | 'B1' | 'B2' | 'B3' | 'B4'
export type Metric = 'throughput' | 'mean' | 'p95'
export type Override = { kind: string; target: string; value: number }
export type Scenario = { topology: string; method: Method; grid: number[]; size: number; p95_limit_ms: number | null; overrides: Override[] }
export type Point = {
  n: number; throughput: number | null; bound: number | null; mean: number | null; p95: number | null
  status: string; slo: string; reasons: string[]; candidates: string[]; assumptions: string[]
  limitations: string[]; pressure: Record<string, number>; seconds: number
}
export type Forecast = {
  settings: Scenario; baseline: Point[]; scenario: Point[]; evidence: string; features_digest: string
  capacity_context: { bound: number | null; candidates: string[]; reasons: string[] }
}
export type NodeSpec = { node_id: string; kind: string; service: string | null; depends_on: string[]; branch_rule: string | null; retry: { max_retries: number; backoff_ms: number } }
export type Service = { service_id: string; worker_count: number; service_time_ms: number; queue_limit: number | null; rate_limit_per_s: number | null; shared_pool: string | null }
export type Demo = {
  family: string; label: string; initial: Forecast; sizes: number[]; seed: number; visits: Record<string, Record<string, number>>
  initial_advice?: Advice; configuration: { workflow: { nodes: NodeSpec[]; version: string }; simulation: { services: Service[] } }
}
export type Catalog = {
  default: string; families: Record<string, string>; demos: Record<string, Demo>
  examples: Record<string, string>; controls: Record<string, string[]>; ranges: Record<string, [number, number]>
}
export type Candidate = {
  concurrency: number; state: string; reasons: string[]; checks: Record<string, string>; evidence_requests: string[]
  prediction: null | { throughput_per_s: number | null; p95_ms: number | null }
}
export type Advice = { evidence: string; records: {
  observation: { p95_ms: number | null; completed: number | null }
  decision: {
    action: string; current: number; proposed: number | null; qualification: string; forecast_queries: number
    reasons: string[]; limitations: string[]; candidates: Candidate[]; observed_checks: Record<string, string>
    throughput_change_per_s: number | null; p95_change_ms: number | null
    cooldown_remaining_ns: number; observation_cohorts: string[]
  }
  timing: { decision_seconds: number; forecast_seconds: number }
}[] }
export type StudyMetric = {
  method: string; regime: string; size: number | null; mae: number | null; p95_mae: number | null
  p95_bias: number | null; mean_mae: number | null; under: number | null; tail_count: number | null
  available: number | null; queries: number | null; seconds: number | null; topology?: string; family?: string
}
export type StudyPoint = {
  topology: string; n: number; measured: number | null; measured_p95: number | null; decision?: string
  predictions: Record<string, { throughput: number | null; p95?: number | null; decision?: string }>
}
export type ResearchPolicy = {
  topology?: string; policy: string; throughput_per_s: number; average_configured_concurrency: number
  violation_windows: number; slo_evaluable_windows: number; false_safe: number; predicted_passes_evaluable: number; decision_seconds: number; abstentions: number
}
export type Study = {
  id: string; title: string; identity: string; document: string; command: string; question: string; design: string
  verdict?: string; calibrations: number; references: number; metrics?: StudyMetric[]; points?: StudyPoint[]
  matrix?: { counts: Record<string, number>; false_safe: number; evaluable_predicted_passes: number }
  policies?: ResearchPolicy[]; workload_policies?: ResearchPolicy[]
}
export type WindowRow = {
  topology: string; policy: string; block: number; epoch: number; regime: string; current: number
  proposed: number | null; action: string; throughput: number | null; p95_ms: number | null; violation: boolean | null; reasons: string[]
}
export type Research = { studies: Study[]; windows: WindowRow[] }

export const methods: Record<Method, string> = {
  B0: 'Linear extrapolation', B1: 'Analytical resource bound', B2: 'Analytical queueing',
  B3: 'Controlled replay', B4: 'Stochastic simulation',
}
export const fields: Record<string, { label: string; unit: string; scale: number; step: number }> = {
  workers: { label: 'Service workers', unit: 'workers', scale: 1, step: 1 },
  holding_time_ns: { label: 'Intrinsic hold', unit: 'ms', scale: 1e6, step: 0.1 },
  shared_capacity: { label: 'Shared pool capacity', unit: 'permits', scale: 1, step: 1 },
  queue_limit: { label: 'Queue limit', unit: 'requests', scale: 1, step: 1 },
  rate_per_s: { label: 'Rate limit', unit: 'req/s', scale: 1, step: 1 },
  think_ns: { label: 'Agent think time', unit: 'ms', scale: 1e6, step: 1 },
}
export const label = (value: string) => value.replaceAll('_', ' ').replaceAll('-', ' ')
export const title = (value: string) => label(value).replace(/\b\w/g, c => c.toUpperCase())
export const fmt = (value: number | null | undefined, digits = 1) =>
  value == null || !Number.isFinite(value) ? '—' : value.toLocaleString('en-US', { maximumFractionDigits: digits, minimumFractionDigits: digits })
export const ordered = (values: number[]) => [...new Set(values)].sort((a, b) => a - b)

export function parseGrid(value: string) {
  const parts = value.split(',').map(x => x.trim())
  if (parts.some(x => !/^\d+$/.test(x))) throw new Error('Enter comma-separated whole numbers.')
  const result = ordered(parts.map(Number))
  if (result.length !== parts.length || result.length > 8 || result.some(x => x < 1 || x > 32)) {
    throw new Error('Use up to eight distinct concurrency points from 1 to 32.')
  }
  return result
}

export function curve(result: Forecast, metric: Metric) {
  return result.scenario.map((p, i) => ({
    n: p.n,
    baseline: metric === 'throughput' && result.settings.method === 'B1' ? result.baseline[i]?.bound ?? null : result.baseline[i]?.[metric] ?? null,
    variant: metric === 'throughput' && result.settings.method === 'B1' ? p.bound : p[metric],
  }))
}

export function scenarioKey(spec: Scenario) {
  return JSON.stringify([spec.topology, spec.method, spec.size, spec.grid, spec.p95_limit_ms,
    spec.overrides.map(o => [o.kind, o.target, o.value]).sort((a,b) => String(a).localeCompare(String(b)))])
}

export function setOverride(spec: Scenario, override: Override): Scenario {
  return {
    ...spec,
    overrides: [...spec.overrides.filter(o => !(o.kind === override.kind && o.target === override.target)), override],
  }
}

export async function api<T>(path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const result = await fetch(path, { signal, ...(body === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  }) })
  const payload = await result.json()
  if (!result.ok) throw new Error(payload.error ?? 'The local request could not complete.')
  return payload as T
}

export function exportJSON(value: unknown, name: string) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2)], { type: 'application/json' }))
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
