/// <reference types="vite/client" />
import source from '../../site/generated/forecasts.json?url'
import type { Demo, Point, Scenario } from '../model'

export type Selection = { topology: string; agents: number; workers: number }
type Curve = { points: Omit<Point, 'seconds'>[]; digest: string; settings: Scenario }
export type Topology = Pick<Demo, 'family' | 'label' | 'configuration'> & {
  service: string
  poolCapacity: number | null
  initialWorkers: number
  curves: Record<number, Curve>
}
export type Matrix = {
  version: number
  engine: string
  research: {
    reports: { title: string; design: string; document: string }[]
    measured: number
    verdict: string
    forecasts: Record<'B3' | 'B4', number>
  }
  families: Record<string, string>
  grid: number[]
  workers: number[]
  demos: Record<string, Topology>
}

export const initial: Selection = { topology: 'invoice-inference', agents: 8, workers: 3 }

export async function loadMatrix(): Promise<Matrix> {
  const response = await fetch(source)
  if (!response.ok) throw Error('Forecast data unavailable')
  const matrix: Matrix = await response.json()
  if (matrix.version !== 1) throw Error('Unsupported forecast version')
  return matrix
}

export function readSelection(matrix: Matrix, search: string): Selection | null {
  const params = new URLSearchParams(search)
  const topology = params.get('topology') ?? initial.topology
  const agents = params.get('agents') ?? String(initial.agents)
  const workers = params.get('workers') ?? String(initial.workers)
  if (
    ['topology', 'agents', 'workers'].some((key) => params.getAll(key).length > 1) ||
    !Object.hasOwn(matrix.demos, topology) ||
    !matrix.grid.map(String).includes(agents) ||
    !matrix.workers.map(String).includes(workers)
  )
    return null
  return { topology, agents: Number(agents), workers: Number(workers) }
}

export function scenarioUrl(selection: Selection) {
  const url = new URL(location.href)
  url.search = new URLSearchParams({
    topology: selection.topology,
    agents: String(selection.agents),
    workers: String(selection.workers),
  }).toString()
  return url
}

export function compare(matrix: Matrix, selection: Selection) {
  const demo = matrix.demos[selection.topology]
  const baseline = demo.curves[demo.initialWorkers]
  const variant = demo.curves[selection.workers]
  const rows = matrix.grid.map((n, i) => {
    if (baseline.points[i].n !== n || variant.points[i].n !== n) throw Error('Grid mismatch')
    return { n, base: baseline.points[i], test: variant.points[i] }
  })
  const current = rows.find((row) => row.n === selection.agents)
  if (!current) throw Error('Unsupported concurrency')
  return { demo, rows, current, variant }
}
