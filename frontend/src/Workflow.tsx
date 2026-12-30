import { useId, useState } from 'react'
import { ArrowUpRight, Crosshair, Focus, GitBranch, Minus, Plus, RotateCcw } from 'lucide-react'
import { fmt, title, type Demo, type Point } from './model'
import { Panel, Tag } from './ui'

const width = 118, stride = 141, height = 45
export function Graph({ demo, selected, onSelect, compact = false }: { demo: Pick<Demo, 'configuration'>; selected: string; onSelect: (id: string) => void; compact?: boolean }) {
  const marker = useId().replaceAll(':', '')
  const [zoom, setZoom] = useState(1)
  const [pan, setPan] = useState({ x: 0, y: 0 })
  const [drag, setDrag] = useState<{ x: number; y: number } | null>(null)
  const nodes = demo.configuration.workflow.nodes
  const byId = new Map(nodes.map(n => [n.node_id, n]))
  const depths = new Map<string, number>()
  function depth(id: string): number {
    if (depths.has(id)) return depths.get(id)!
    const parents = byId.get(id)?.depends_on ?? []
    const d = parents.length ? 1 + Math.max(...parents.map(depth)) : 0
    depths.set(id, d)
    return d
  }
  const columns = Array.from({ length: 1 + Math.max(...nodes.map(n => depth(n.node_id))) }, (_, col) => nodes.filter(n => depth(n.node_id) === col))
  const graphWidth = columns.length * stride + 20
  const graphHeight = Math.max(190, Math.max(...columns.map(c => c.length)) * 70 + 54)
  const coords = new Map(columns.flatMap((column, i) => column.map((node, j) => [node.node_id, { x: 18 + stride * i, y: graphHeight / 2 - height / 2 + (j - (column.length - 1) / 2) * 70 }] as const)))
  function reset() { setZoom(1); setPan({ x: 0, y: 0 }) }
  return <div className={`graph-shell ${compact ? 'compact' : ''}`}>
    {!compact && <div className="graph-controls">
      <button aria-label="Zoom out" onClick={() => setZoom(v => Math.max(0.65, v - 0.2))}><Minus size={15}/></button>
      <button aria-label="Zoom in" onClick={() => setZoom(v => Math.min(2.5, v + 0.2))}><Plus size={15}/></button>
      <button aria-label="Fit graph" onClick={reset}><Focus size={15}/></button>
      <button aria-label="Reset graph" onClick={reset}><RotateCcw size={14}/></button>
    </div>}
    <svg viewBox={`0 0 ${graphWidth} ${graphHeight}`} role="group" aria-label={`${compact ? 'Overview' : 'Workflow explorer'} graph`}
      onPointerDown={e => { if (compact || (e.target as Element).closest('.graph-node') || e.button !== 0) return; setDrag({ x: e.clientX, y: e.clientY }); e.currentTarget.setPointerCapture(e.pointerId) }}
      onPointerMove={e => { if (!drag) return; const ratio = graphWidth / e.currentTarget.clientWidth; setPan(p => ({ x: p.x + (e.clientX - drag.x) * ratio, y: p.y + (e.clientY - drag.y) * ratio })); setDrag({ x: e.clientX, y: e.clientY }) }}
      onPointerUp={() => setDrag(null)} onPointerCancel={() => setDrag(null)}
      onKeyDown={e => { if (e.target !== e.currentTarget) return; const dirs: Record<string, [number, number]> = { ArrowLeft:[-30,0], ArrowRight:[30,0], ArrowUp:[0,-30], ArrowDown:[0,30] }; const d=dirs[e.key]; if (!d) return; e.preventDefault(); setPan(p=>({x:p.x+d[0],y:p.y+d[1]})) }} tabIndex={compact ? undefined : 0}>
      <defs><marker id={marker} markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto"><path d="M0 0L6 3L0 6Z" fill="var(--axis)"/></marker></defs>
      <g transform={`translate(${pan.x + graphWidth * (1 - zoom) / 2} ${pan.y + graphHeight * (1 - zoom) / 2}) scale(${zoom})`}>
        {nodes.flatMap(n => n.depends_on.map(parent => {
          const a = coords.get(parent)!, b = coords.get(n.node_id)!
          const ay = a.y + height / 2, by = b.y + height / 2, start = a.x + width, stop = b.x - 4
          const mid = (start + stop) / 2
          // Long cross-layer dependencies take a separate upper or lower lane.
          const long = depth(n.node_id) - depth(parent) > 1
          const lane = ay <= by ? 17 + (depth(parent) % 3) * 7 : graphHeight - 17 - (depth(parent) % 3) * 7
          const path = long
            ? `M${start} ${ay} H${start + 10} V${lane} H${stop - 8} V${by} H${stop}`
            : `M${start} ${ay} C${mid} ${ay} ${mid} ${by} ${stop} ${by}`
          return <path key={`${parent}/${n.node_id}`} d={path} fill="none" className={`graph-edge ${n.branch_rule || byId.get(parent)?.branch_rule ? 'conditional' : ''}`} markerEnd={`url(#${marker})`}/>
        }))}
        {nodes.map(n => {
          const p = coords.get(n.node_id)!, service = demo.configuration.simulation.services.find(s => s.service_id === n.service)
          const type = service?.shared_pool ? 'pooled' : n.kind === 'llm' ? 'inference' : n.branch_rule ? 'conditional' : n.service ? 'service' : 'local'
          return <g key={n.node_id} className={`graph-node ${type} ${selected === n.node_id ? 'picked' : ''}`}
            transform={`translate(${p.x} ${p.y})`} role="button" tabIndex={0} aria-label={`Inspect ${title(n.node_id)}`} aria-pressed={selected === n.node_id}
            onClick={() => onSelect(n.node_id)} onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onSelect(n.node_id) } }}>
            <rect className="node-bg" width={width} height={height} rx="6"/>
            <rect className="node-icon" x="8" y="10" width="18" height="18" rx="4"/>
            <path d={n.branch_rule ? 'M13 22h4l4-7m-4 7 4 3' : 'M13 18h7m-7 4h7'} fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round"/>
            <text x="32" y="19" className="node-title">{title(n.node_id)}</text>
            <text x="32" y="33" className="node-sub">{service?.shared_pool ? 'Shared pool' : n.kind === 'llm' ? 'Inference' : n.branch_rule ? 'Conditional' : n.service ? 'Service' : 'Local operation'}</text>
          </g>
        })}
      </g>
    </svg>
  </div>
}

export function Workflow({ demo, size, selected, point, onSelect, explore }: { demo: Demo; size: number; selected: string; point?: Point; onSelect: (id: string) => void; explore: (service: string) => void }) {
  const nodes = demo.configuration.workflow.nodes
  const node = nodes.find(n => n.node_id === selected) ?? nodes[0]
  const service = demo.configuration.simulation.services.find(s => s.service_id === node.service)
  const pressure = service ? point?.pressure[`services.${service.service_id}`] : undefined
  const visits = node.service ? demo.visits[String(size)]?.[node.node_id] ?? 0 : null
  const peers = service?.shared_pool ? demo.configuration.simulation.services.filter(s => s.shared_pool === service.shared_pool).map(s => s.service_id) : []
  return <div className="workflow-layout">
    <Panel title="Execution graph" note={`${nodes.length} operations · workflow ${demo.configuration.workflow.version}`} aside={<Tag><GitBranch size={13}/> Configured graph</Tag>}>
      <Graph key={demo.configuration.workflow.nodes[0].node_id + demo.label} demo={demo} selected={node.node_id} onSelect={onSelect}/>
      <div className="graph-legend"><span><i/> Service</span><span><i className="teal"/> Inference</span><span><i className="purple"/> Shared pool</span><span><i className="amber"/> Conditional edge</span></div>
    </Panel>
    <Panel title={title(node.node_id)} note="Selected operation" aside={<Crosshair size={17} className="accent"/>}>
      <dl className="detail-list">
        <dt>Operation type</dt><dd>{title(node.kind)}</dd>
        <dt>Service identity</dt><dd>{service?.service_id ?? 'Local operation'}</dd>
        <dt>Dependencies</dt><dd>{node.depends_on.join(', ') || 'Entry operation'}</dd>
        <dt>Branch condition</dt><dd>{node.branch_rule ? title(node.branch_rule) : 'Always eligible'}</dd>
        <dt>Retry policy</dt><dd>{node.retry.max_retries ? `${node.retry.max_retries} retries · ${node.retry.backoff_ms} ms backoff` : 'No retries'}</dd>
        <dt>Workers</dt><dd>{service?.worker_count ?? '—'}</dd>
        <dt>Intrinsic hold</dt><dd>{service ? `${service.service_time_ms} ms` : '—'}</dd>
        <dt>Queue limit</dt><dd>{service?.queue_limit ?? 'Default model limit'}</dd>
        <dt>Rate limit</dt><dd>{service?.rate_limit_per_s != null ? `${service.rate_limit_per_s} req/s` : 'Undeclared'}</dd>
        <dt>Shared pool</dt><dd>{service?.shared_pool ?? 'None'}{peers.length > 0 && <small>{peers.join(', ')}</small>}</dd>
        <dt>Forecast pressure</dt><dd>{pressure == null ? 'Unavailable at selected point' : `${fmt(pressure * 100)}% modeled busy`}</dd>
        <dt>Calibration visits</dt><dd>{visits == null ? "No service visit" : `${visits} in ${size} simulated workflows`}</dd>
      </dl>
      <div className="panel-footer"><Tag>Bundled configuration</Tag>{service && <button className="text-button" onClick={() => explore(service.service_id)}>Explore this resource <ArrowUpRight size={15}/></button>}</div>
    </Panel>
  </div>
}
