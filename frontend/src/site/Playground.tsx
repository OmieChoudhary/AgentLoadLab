import { useState } from 'react'
import {
  Activity,
  ArrowDown,
  ArrowUp,
  Check,
  ChevronDown,
  CircleHelp,
  Link2,
  RotateCcw,
  SlidersHorizontal,
} from 'lucide-react'
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { fmt, title, type Metric } from '../model'
import { compare, initial, scenarioUrl, type Matrix, type Selection } from './provider'

const metrics = {
  throughput: ['Throughput', 'workflows/s'],
  mean: ['Mean latency', 'ms'],
  p95: ['P95 latency', 'ms'],
} as const

function Change({ before, after, metric }: { before: number | null; after: number | null; metric: Metric }) {
  if (before == null || after == null || !before) return null
  const delta = ((after - before) / before) * 100
  if (!delta) return <small>Unchanged</small>
  const Arrow = delta > 0 ? ArrowUp : ArrowDown
  return (
    <small className={delta > 0 === (metric === 'throughput') ? 'better' : 'worse'}>
      <Arrow aria-hidden="true" size={13} />
      <span className="sr">{delta > 0 ? 'Higher by ' : 'Lower by '}</span>
      {Math.abs(delta).toFixed(1)}%
    </small>
  )
}

function Choices({
  label,
  values,
  selected,
  change,
}: {
  label: string
  values: number[]
  selected: number
  change: (n: number) => void
}) {
  return (
    <fieldset>
      <legend>{label}</legend>
      <div className="choices">
        {values.map((n) => (
          <button key={n} aria-pressed={n === selected} onClick={() => change(n)}>
            {n}
          </button>
        ))}
      </div>
    </fieldset>
  )
}

export function Playground({
  matrix,
  selection,
  onChange,
}: {
  matrix: Matrix
  selection: Selection
  onChange: (selection: Selection) => void
}) {
  const { demo, current, rows, variant } = compare(matrix, selection)
  const [metric, setMetric] = useState<Metric>('throughput')
  const [copy, setCopy] = useState('')
  const { agents, workers } = selection
  const [name, unit] = metrics[metric]
  const service = demo.service === 'llm' ? 'LLM' : title(demo.service)
  const series = rows.map(({ n, base, test }) => ({ n, baseline: base[metric], scenario: test[metric] }))
  const update = (next: Partial<Selection>) => {
    setCopy('')
    onChange({ ...selection, ...next })
  }
  const copyLink = async () => {
    const url = scenarioUrl(selection)
    url.hash = 'playground'
    try {
      await navigator.clipboard.writeText(url.href)
      setCopy('Copied')
    } catch {
      setCopy(url.href)
    }
  }
  const workerLabel = (n: number) => n + (n === 1 ? ' worker' : ' workers')
  const unavailable = rows.filter((r) => r.test.status !== 'predicted' || r.base.status !== 'predicted')
  return (
    <section id="playground">
      <div className="kicker">Interactive playground</div>
      <h2>
        {selection.topology === initial.topology && selection.agents === initial.agents
          ? 'What happens when eight agents share one inference worker?'
          : matrix.families[demo.family] + ' · ' + agents + ' concurrent agents'}
      </h2>
      <p>
        Change the load or worker count, then select a metric to inspect its curve. Each comparison holds the
        other services fixed.
      </p>
      <div className="console">
        <div className="bar">
          <h3>
            <SlidersHorizontal />
            Forecast comparison
          </h3>
          <div className="actions">
            <button
              onClick={() => {
                setMetric('throughput')
                update(initial)
              }}
            >
              <RotateCcw />
              Reset
            </button>
            <button onClick={copyLink}>
              {copy === 'Copied' ? <Check /> : <Link2 />}
              {copy === 'Copied' ? copy : 'Share scenario'}
            </button>
          </div>
        </div>
        <div className="disclosure">
          <Activity size={17} /> Precomputed conditional forecasts · Synthetic workflows · B3 controlled
          replay
        </div>
        {copy.startsWith('http') && (
          <input aria-label="Scenario link" readOnly onFocus={(e) => e.target.select()} value={copy} />
        )}
        <div className="experiment">
          <div className="inputs">
            <label>
              Workflow
              <select
                value={demo.family}
                onChange={(e) => {
                  const topology = Object.keys(matrix.demos)
                    .sort()
                    .find((key) => matrix.demos[key].family === e.target.value)!
                  update({ topology })
                }}
              >
                {['invoice', 'support-rag', 'engineering-agent'].map((k) => (
                  <option value={k} key={k}>
                    {matrix.families[k]}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Infrastructure
              <select value={selection.topology} onChange={(e) => update({ topology: e.target.value })}>
                {Object.entries(matrix.demos)
                  .filter(([, d]) => d.family === demo.family)
                  .map(([key, d]) => (
                    <option key={key} value={key}>
                      {d.label}
                    </option>
                  ))}
              </select>
            </label>
            <Choices
              label="Concurrent agents"
              values={matrix.grid}
              selected={agents}
              change={(agents) => update({ agents })}
            />
            <Choices
              label={service + ' workers'}
              values={matrix.workers}
              selected={workers}
              change={(workers) => update({ workers })}
            />
            <p className="hint">
              <CircleHelp size={17} />
              {demo.poolCapacity
                ? 'The shared pool still has ' +
                  demo.poolCapacity +
                  ' permits. Adding workers alone may leave throughput unchanged.'
                : 'Agents submit work. Workers handle requests in parallel. Extra requests wait in a queue.'}
            </p>
            <a href="#workflows">Explore this workflow →</a>
          </div>
          <div className="results">
            <div className="legend">
              <span>
                <i />
                Baseline · {workerLabel(demo.initialWorkers)}
              </span>
              <span>
                <i />
                Scenario · {workerLabel(workers)}
              </span>
            </div>
            <div className="metrics" aria-live="polite">
              {(Object.keys(metrics) as Metric[]).map((key) => {
                const before = current.base[key],
                  after = current.test[key]
                return (
                  <button key={key} onClick={() => setMetric(key)} aria-pressed={key === metric}>
                    <span>{metrics[key][0]}</span>
                    <strong>
                      {after == null ? '—' : Number(after.toFixed(1))} <em>{metrics[key][1]}</em>
                    </strong>
                    <div>
                      From {before == null ? '—' : Number(before.toFixed(1))}{' '}
                      <Change before={before} after={after} metric={key} />
                    </div>
                  </button>
                )
              })}
            </div>
            <div className="chartTitle">
              <h3>{name} vs. concurrency</h3>
              <span>{unit}</span>
            </div>
            <div className="plot">
              <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                <LineChart data={series} margin={{ top: 12, left: 0, right: 14, bottom: 0 }}>
                  <CartesianGrid vertical={false} stroke="#dfe6f0" strokeDasharray="4 4" />
                  <XAxis
                    dataKey="n"
                    type="number"
                    domain={[2, 32]}
                    ticks={matrix.grid}
                    tickLine={false}
                    axisLine={false}
                    tickMargin={9}
                    minTickGap={3}
                  />
                  <YAxis width={43} axisLine={false} tickLine={false} tickMargin={9} />
                  <Tooltip
                    formatter={(value) => Number(value).toFixed(1) + ' ' + unit}
                    labelFormatter={(n) => n + ' agents'}
                    filterNull
                  />
                  {metric === 'p95' && (
                    <ReferenceLine
                      y={variant.settings.p95_limit_ms!}
                      stroke="#ad6a04"
                      strokeDasharray="6 4"
                      ifOverflow="extendDomain"
                      label={{
                        value: 'Example objective · 180 ms',
                        fill: '#905000',
                        position: 'insideBottomRight',
                      }}
                    />
                  )}
                  <ReferenceLine x={agents} stroke="#8ea4d7" strokeDasharray="4 4" />
                  <Line
                    dataKey="baseline"
                    name="Baseline"
                    stroke="#647894"
                    strokeDasharray="6 4"
                    strokeWidth={2}
                    dot={{ r: 3, fill: 'white' }}
                    isAnimationActive={false}
                  />
                  <Line
                    dataKey="scenario"
                    name="Scenario"
                    stroke="#245ff0"
                    strokeWidth={3}
                    dot={{ r: 4, fill: 'white' }}
                    isAnimationActive={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
            <div className="axis">Concurrent agents</div>
            {unavailable.map((r) => (
              <p role="status" key={r.n}>
                {r.n} agents · Forecast withheld ·{' '}
                {[...r.test.reasons, ...r.base.reasons]
                  .map((reason) =>
                    reason === 'offer_budget_exhausted'
                      ? 'Replay reached its 500-workflow limit before completing the evaluation. The gap means no estimate is available'
                      : title(reason),
                  )
                  .join(', ')}
                .
              </p>
            ))}
            <details>
              <summary>
                Results table and assumptions <ChevronDown size={16} />
              </summary>
              <p>
                Only the eight marked loads were evaluated. Lines guide the eye. P95 is the time by which
                approximately 95% of completions occur. The playground’s example P95 objective is 180 ms.
              </p>
              <table>
                <caption>
                  {name} ({unit})
                </caption>
                <thead>
                  <tr>
                    <th>Agents</th>
                    <th>Baseline</th>
                    <th>Scenario</th>
                  </tr>
                </thead>
                <tbody>
                  {series.map((r) => (
                    <tr key={r.n}>
                      <td>{r.n}</td>
                      <td>{fmt(r.baseline, 2)}</td>
                      <td>{fmt(r.scenario, 2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p>
                B3 controlled replay · 25 simulated calibration workflows · Seed 9017 · Declared timing ·
                Hypothetical worker counts
              </p>
              <ul>
                {[...current.test.assumptions, ...current.test.limitations].map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </details>
          </div>
        </div>
      </div>{' '}
    </section>
  )
}
