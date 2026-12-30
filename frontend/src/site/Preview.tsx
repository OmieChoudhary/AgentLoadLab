import { Activity, ArrowRight } from 'lucide-react'
import { compare, type Matrix, type Selection } from './provider'

export function Preview({
  matrix,
  selection,
  change,
}: {
  matrix: Matrix
  selection: Selection
  change: (next: Selection) => void
}) {
  const { demo, current, rows } = compare(matrix, selection)
  const max =
    Math.ceil(Math.max(...rows.flatMap((r) => [r.test.throughput ?? 0, r.base.throughput ?? 0])) / 40) * 40
  const x = (n: number) => 40 + (n - 2) * 14
  const y = (v: number) => 177 - (154 * v) / max
  const service =
    ({ llm: 'inference', erp: 'ERP', api: 'API', 'shared-api': 'API' } as Record<string, string>)[
      demo.service
    ] ?? demo.service
  return (
    <div className="preview">
      <div className="previewHead">
        <Activity size={19} /> {matrix.families[demo.family]} <span>B3 replay</span>
      </div>
      <div className="previewBody">
        <div className="readout" aria-live="polite">
          <div>
            Throughput · workflows/s
            <strong>
              {current.base.throughput} <ArrowRight /> <span>{current.test.throughput ?? '—'}</span>
            </strong>
          </div>
          <div>
            P95 latency · ms
            <strong>
              {current.base.p95} <ArrowRight /> <span>{current.test.p95 ?? '—'}</span>
            </strong>
          </div>
        </div>
        <div className="curveLabel">Throughput (workflows/s) by concurrent agents</div>
        <svg
          viewBox="0 0 480 210"
          role="img"
          aria-label={`Predicted throughput in workflows per second by concurrent agents. Baseline ${demo.initialWorkers} workers, comparison ${selection.workers}. Full data in playground.`}
        >
          {Array.from({ length: 5 }, (_, i) => (i * max) / 4).map((v) => (
            <g key={v}>
              <path d={`M40 ${y(v)}H460`} stroke="#314561" strokeDasharray="3 4" />
              <text x="30" y={y(v) + 4} textAnchor="end">
                {v}
              </text>
            </g>
          ))}
          {matrix.grid.map((n) => (
            <text
              key={n}
              x={x(n)}
              y="200"
              textAnchor="middle"
              fill={n === selection.agents ? 'white' : undefined}
            >
              {n}
            </text>
          ))}
          <path d={`M${x(selection.agents)} 12V181`} stroke="#dae7ff" strokeDasharray="3 4" />
          {(['base', 'test'] as const).map((key) => (
            <g key={key} stroke={key === 'base' ? '#91aeff' : '#56ebcc'} fill="#0e1d37" strokeWidth="2.8">
              {rows.map((r, i) => {
                const v = r[key].throughput,
                  prev = rows[i - 1]
                if (v === null) return null
                const before = prev?.[key].throughput
                return (
                  <g key={r.n}>
                    {before != null && (
                      <line
                        x1={x(prev.n)}
                        y1={y(before)}
                        x2={x(r.n)}
                        y2={y(v)}
                        strokeDasharray={key === 'base' ? '6 5' : undefined}
                      />
                    )}
                    <circle
                      cx={x(r.n)}
                      cy={y(v)}
                      r={selection.agents === r.n ? 6 : 3.4}
                      fill={selection.agents === r.n ? 'white' : undefined}
                    />
                  </g>
                )
              })}
            </g>
          ))}
        </svg>
        <div className="previewKey">
          <span>
            Baseline · {demo.initialWorkers} worker{demo.initialWorkers === 1 ? '' : 's'}
          </span>
          <span>
            {selection.workers} {service} worker{selection.workers === 1 ? '' : 's'}
          </span>
        </div>
        <label>
          Concurrent agents
          <select
            value={selection.agents}
            onChange={(e) => change({ ...selection, agents: Number(e.target.value) })}
          >
            {matrix.grid.map((n) => (
              <option key={n} value={n}>
                {n} agents
              </option>
            ))}
          </select>
        </label>
        <div className="fine">
          Precomputed synthetic forecast{current.test.throughput == null ? ' · Replay limit reached' : ''}
        </div>
      </div>
    </div>
  )
}
