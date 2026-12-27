import { useEffect, useRef, useState, type ChangeEvent } from 'react'
import { Activity, ArrowDownToLine, ArrowDownRight, ArrowRight, ArrowUpRight, Clock3, Gauge, Layers3, Minus, RefreshCw, Save, ScanLine, SlidersHorizontal, TriangleAlert, Upload } from 'lucide-react'
import { api, curve, exportJSON, fields, fmt, methods, ordered, parseGrid, scenarioKey, setOverride, title, type Advice, type Catalog, type Demo, type Forecast, type Method, type Metric, type Scenario } from './model'
import { Busy, Chart, Notice, Panel, Status, Table, Tag, colors } from './ui'
import { Graph } from './Workflow'

const chartNames: Record<Metric, string> = { throughput: 'Throughput', mean: 'Mean latency', p95: 'P95 latency' }
const units: Record<Metric, string> = { throughput: 'workflows/s', mean: 'ms', p95: 'ms' }

function CurvePanel({ metric, forecast, current }: { metric: Metric; forecast: Forecast; current: number }) {
  const kind = forecast.settings.method === 'B1' && metric === 'throughput' ? 'Analytical throughput bound' : chartNames[metric]
  return <Panel title={`${kind} vs. concurrency`} note={units[metric]} aside={<span className={`series-key ${metric === 'p95' ? 'teal' : ''}`}>{forecast.settings.method}</span>}>
    <Chart data={curve(forecast, metric)} series={forecast.settings.overrides.length
      ? [{ key: 'baseline', name: 'Baseline', color: colors[0], dash: '5 4' }, { key: 'variant', name: 'Hypothetical', color: colors[1] }]
      : [{ key: 'baseline', name: kind, color: metric === 'p95' ? colors[1] : colors[0] }]}
      unit={units[metric]} refValue={metric === 'p95' ? forecast.settings.p95_limit_ms : undefined} selected={current} sync="forecast" height={210}/>
  </Panel>
}

export function Overview({ demo, forecast, current, setCurrent, graph, explore, advice }: {
  demo: Demo; forecast: Forecast; current: number; setCurrent: (n: number) => void; graph: (node?: string) => void; explore: () => void; advice: () => void
}) {
  const point = forecast.scenario.find(p => p.n === current)
  const capacity = forecast.capacity_context
  const pressure = Object.entries(point?.pressure ?? {}).filter(([key]) => key.startsWith("services.")).sort((a,b)=>b[1]-a[1]).slice(0,3)
  const preview = current === 8 && scenarioKey(forecast.settings) === scenarioKey(demo.initial.settings) ? demo.initial_advice?.records.at(-1)?.decision : undefined
  const cards = [
    { name: 'Selected concurrency', val: current, unit: 'agents', foot: 'Logical workflow population', icon: Layers3, tone: 'blue', digits: 0 },
    { name: forecast.settings.method === 'B1' ? 'Throughput bound' : 'Forecast throughput', val: point?.throughput ?? point?.bound, unit: 'workflows/s', foot: forecast.settings.method + ' · ' + methods[forecast.settings.method], icon: Gauge, tone: 'blue' },
    { name: 'Mean latency', val: point?.mean, unit: 'ms', foot: 'Modeled workflow completion', icon: Clock3, tone: 'teal' },
    { name: 'P95 latency', val: point?.p95, unit: 'ms', foot: forecast.settings.p95_limit_ms == null ? 'No latency objective declared' : `P95 objective · ${forecast.settings.p95_limit_ms} ms`, icon: Activity, tone: 'teal' },
  ]
  return <>
    <div className="page-heading overview-head"><div><h1>Forecast how your AI agents scale.</h1><p>Explore throughput, latency, infrastructure bottlenecks and concurrency trade-offs before committing resources.</p></div><button className="primary" onClick={explore}><SlidersHorizontal size={16}/> Scale playground <ArrowRight size={15}/></button></div>
    <div className="section-toolbar"><div><span className="lamp blue"/> <strong>Forecast overview</strong><span className="toolbar-detail"> · {demo.label}</span></div><div className="select-inline"><label htmlFor="overview-current">Operating point</label><select id="overview-current" value={current} onChange={e => setCurrent(Number(e.target.value))}>{forecast.settings.grid.map(n => <option key={n} value={n}>{n} agents</option>)}</select></div></div>
    <div className="metric-grid">{cards.map(({ name, val, unit, foot, icon: Icon, tone, digits }) => <section className="metric-card" key={name}>
      <div className="metric-label"><span>{name}</span><span className={`icon-tile ${tone}`}><Icon size={16}/></span></div>
      <div className="metric-number">{fmt(val, digits)} <span>{unit}</span></div><p>{foot}</p>
    </section>)}</div>
    <div className="chart-grid"><CurvePanel metric="throughput" forecast={forecast} current={current}/><CurvePanel metric="p95" forecast={forecast} current={current}/></div>
    <div className="overview-bottom">
      <Panel title="Workflow topology" note="Configured dependencies and service routes" aside={<button className="text-button" onClick={() => graph()}>Open explorer <ArrowUpRight size={15}/></button>}>
        <Graph demo={demo} compact selected="" onSelect={graph}/>
      </Panel>
      <Panel title="Capacity & advice" note="Evidence at this operating point">
        <div className="stack summary-body">
          <div className="summary-row"><div className="icon-tile teal"><Layers3 size={16}/></div><div><h3>Analytical resource candidate</h3>
            <p>{capacity.candidates.length ? capacity.candidates.map(c => c.split(".").at(-1)?.toUpperCase()).join(" · ") : 'Unavailable for this declaration set'}</p></div>
            {capacity.bound != null && <Tag tone="teal">{fmt(capacity.bound)} /s bound</Tag>}</div>
          <div className="summary-row"><div className="icon-tile amber"><TriangleAlert size={16}/></div><div><h3>Experimental advice</h3><p>{preview ? `${title(preview.action)} · ${preview.current} → ${preview.proposed ?? "—"} agents` : "Evaluate the selected operating point."}</p></div>
            <button className="text-button" onClick={advice}>Review <ArrowUpRight size={14}/></button></div>
        </div>
        {pressure.length>0 && <div className="pressure-summary"><h3>Modeled resource utilization</h3>{pressure.map(([name,value])=><div key={name}><span>{title(name.split(".").at(-1) ?? name)}</span><progress max={1} value={value} aria-label={name}/><strong>{fmt(value*100,0)}%</strong></div>)}</div>}
      </Panel>
    </div>
    <Notice tone="warning"><strong>Conditional evidence.</strong> Simulated calibration supports comparisons under the stated assumptions. Historical invoice safety verdict remains <strong>NO-GO</strong>.</Notice>
  </>
}

export function Playground({ catalog, demo, current, setCurrent, draft, update, forecast, busy, error, run, reset, cancel, resource, setResource }: {
  catalog: Catalog; demo: Demo; current: number; setCurrent: (n: number) => void; draft: Scenario; update: (s: Scenario) => void
  forecast: Forecast; busy: boolean; error: string; run: (s: Scenario) => void; reset: () => void; cancel: () => void; resource: string; setResource: (s: string) => void
}) {
  const [gridText, setGridText] = useState(draft.grid.join(', '))
  const [gridError, setGridError] = useState('')
  const [storage, setStorage] = useState('')
  const [formError, setFormError] = useState('')
  useEffect(() => { setGridText(draft.grid.join(', ')); setGridError('') }, [draft.grid])
  const choices = catalog.controls[draft.method] ?? []
  const services = demo.configuration.simulation.services
  const selected = services.find(s => s.service_id === resource) ?? services[0]
  const pools = [...new Set(services.flatMap(s => s.shared_pool ? [s.shared_pool] : []))]
  const savedKey = `all-scenario-${draft.topology}`
  const stale = scenarioKey(draft) !== scenarioKey(forecast.settings)
  const changeGrid = (text: string) => {
    setGridText(text)
    try { const grid = parseGrid(text); setGridError(''); update({ ...draft, grid }) } catch (e) { setGridError((e as Error).message) }
  }
  const put = (kind: string, target: string, input: string) => {
    setFormError('')
    if (input === '' || Number(input) === nominalValue(kind, target)) {
      if (draft.overrides.some(o => o.kind === kind && o.target === target)) update({ ...draft, overrides: draft.overrides.filter(o => o.kind !== kind || o.target !== target) })
      return
    }
    const field = fields[kind], range = catalog.ranges[kind], value = Number(input) * field.scale
    const integer = kind !== 'rate_per_s'
    if (!Number.isFinite(value) || value < range[0] || value > range[1] || (integer && field.scale === 1 && !Number.isInteger(value))) {
      setFormError(`${field.label} must be between ${range[0]/field.scale} and ${range[1]/field.scale} ${field.unit}${integer && field.scale === 1 ? ' (whole numbers)' : ''}.`)
      return
    }
    const next = setOverride(draft, { kind, target, value: integer ? Math.round(value) : value })
    if (scenarioKey(next) !== scenarioKey(draft)) update(next)
  }
  const nominalValue = (kind: string, target: string) => {
    if (kind === 'think_ns') return 0
    const svc = kind === 'shared_capacity' ? services.find(s => s.shared_pool === target) : selected
    return ({ workers: svc?.worker_count, holding_time_ns: svc?.service_time_ms, shared_capacity: svc?.worker_count,
      rate_per_s: svc?.rate_limit_per_s, queue_limit: svc?.queue_limit })[kind] ?? ''
  }
  const sourceValue = (kind: string, target: string) => {
    const override = draft.overrides.find(o => o.kind === kind && o.target === target)
    return override ? override.value / fields[kind].scale : nominalValue(kind, target)
  }
  const control = (kind: string, target: string) => {
    const field = fields[kind], range = catalog.ranges[kind]
    if (!field || !range) return null
    return <label key={kind + target} className="field">{field.label}{kind === 'shared_capacity' && <small>{target}</small>}
      <div className="with-unit"><input type="number" key={`${draft.method}-${draft.topology}-${kind}-${target}-${sourceValue(kind, target)}`}
        aria-label={field.label} min={range[0]/field.scale} max={range[1]/field.scale} step={field.step} defaultValue={sourceValue(kind,target)}
        placeholder="Undeclared" onBlur={e => put(kind, target, e.currentTarget.value)} onKeyDown={e => { if (e.key === 'Enter') e.currentTarget.blur() }}/><span>{field.unit}</span></div>
    </label>
  }
  const apply = () => {
    try { run({ ...draft, grid: parseGrid(gridText) }) } catch (e) { setGridError((e as Error).message) }
  }
  return <>
    <div className="page-heading"><div><h1>Scale playground</h1><p>Change infrastructure assumptions and compare forecasts at explicit concurrency points.</p></div><div className="actions"><button onClick={() => { reset(); setFormError(''); setStorage('Baseline restored.') }}><RefreshCw size={15}/> Reset</button>{busy && <button onClick={cancel}>Cancel request</button>}<button className="primary" onClick={apply} disabled={busy || !!gridError || !!formError}>{busy ? <Busy/> : <><Activity size={16}/> Run forecast</>}</button></div></div>
    {error && <Notice tone="error">{error}</Notice>}
    <div className="playground-layout"><div className="stack setup-column">
      <Panel title="Forecast setup" note="Bundled simulated calibration">
        <div className="form">
          <label className="field">Estimator<select aria-label="Estimator" value={draft.method} onChange={e => { setFormError('');update({ ...draft, method:e.target.value as Method, overrides: [] }) }}>{Object.entries(methods).map(([m,n]) => <option key={m} value={m}>{m} · {n}</option>)}</select></label>
          <label className="field">Calibration sample<select aria-label="Calibration sample" value={draft.size} onChange={e => update({ ...draft, size:Number(e.target.value) })}>{demo.sizes.map(n => <option key={n} value={n}>{n} workflows · simulated N=1</option>)}</select></label>
          <label className="field">Candidate grid<input aria-label="Candidate grid" value={gridText} onChange={e => changeGrid(e.target.value)} aria-invalid={!!gridError}/><small>Comma-separated. Up to 8 points.</small></label>
          {gridError && <p className="input-error" role="alert">{gridError}</p>}
          <label className="field">Current concurrency<select aria-label="Current concurrency" value={current} onChange={e => setCurrent(Number(e.target.value))}>{ordered([...draft.grid, current]).map(n => <option key={n} value={n}>{n} agents</option>)}</select></label>
          <label className="field">P95 objective<div className="with-unit"><input aria-label="P95 objective" type="number" min={1} max={10000} value={draft.p95_limit_ms ?? ''} onChange={e => update({ ...draft, p95_limit_ms:e.target.value ? Number(e.target.value) : null })}/><span>ms</span></div><small>Leave blank to omit the SLO check.</small></label>
        </div>
      </Panel>
      <Panel title="Resource assumptions" note="Edits are hypothetical · units shown" aside={<SlidersHorizontal size={16} className="muted"/>}>
        {choices.length ? <div className="form">
          <label className="field">Service<select aria-label="Service" value={selected.service_id} onChange={e => { setFormError(''); setResource(e.target.value) }}>{services.map(s => <option key={s.service_id} value={s.service_id}>{title(s.service_id)}</option>)}</select></label>
          {['workers','holding_time_ns','queue_limit','rate_per_s'].filter(k => choices.includes(k)).map(k => control(k, selected.service_id))}
          {choices.includes('shared_capacity') && pools.map(p => control('shared_capacity', p))}
          {choices.includes('think_ns') && control('think_ns', 'workflow')}
          {formError && <p className="input-error" role="alert">{formError}</p>}
          {draft.overrides.length > 0 && <div className="override-list">{draft.overrides.map(o => <button key={o.kind+o.target} onClick={() => update({ ...draft, overrides: draft.overrides.filter(r => r !== o) })}><Minus size={13}/>{title(o.target)} · {fields[o.kind]?.label}</button>)}</div>}
        </div> : <p className="empty-copy">This estimator uses observed low-load exposure and does not model infrastructure overrides.</p>}
      </Panel>
      <div className="actions scenario-actions"><button onClick={() => { try { localStorage.setItem(savedKey, JSON.stringify(draft)); setStorage('Scenario saved on this browser.') } catch { setStorage('Browser storage is unavailable.') } }}><Save size={15}/> Save</button><button onClick={() => { try { const value = localStorage.getItem(savedKey); if (value) { const data = JSON.parse(value) as Scenario; if (data.topology !== draft.topology || !methods[data.method]) throw new Error('Invalid saved scenario'); parseGrid(data.grid.join(',')); update(data); setStorage('Saved settings restored. Run forecast to apply.') } else setStorage('No saved scenario for this topology.') } catch { setStorage('Could not restore saved settings.') } }}>Restore saved</button></div>
      {storage && <small className="muted" role="status">{storage}</small>}
    </div>
    <div className="stack result-column">
      {stale && <Notice><strong>Pending settings.</strong> Charts show the last completed forecast. Run forecast to apply the current settings.</Notice>}
      {forecast.settings.method === 'B2' && <Notice>Analytical queueing uses an independent service approximation. It can abstain when this topology falls outside model support.</Notice>}
      {forecast.settings.method === 'B1' && <Notice>Analytical resource bounds are modeled upper limits. The bound is not a realized throughput forecast.</Notice>}
      {(['throughput', 'mean', 'p95'] as const).map(metric => <CurvePanel key={metric} metric={metric} forecast={forecast} current={current}/>)}
      <Panel title="Candidate results" note="All requested points, including unsupported or guarded results" aside={<button onClick={() => exportJSON(forecast, 'agentloadlab-scenario.json')}><ArrowDownToLine size={16}/> Export JSON</button>}>
        <Table headers={['Agents', forecast.settings.method === 'B1' ? 'Bound /s' : 'Throughput /s', 'Mean (ms)', 'P95 (ms)', 'SLO check', 'Eligibility']} rows={forecast.scenario.map(p => [
          <button className="text-button numeric" onClick={() => setCurrent(p.n)} aria-pressed={p.n === current}>{p.n}</button>,
          fmt(p.throughput ?? p.bound,2), fmt(p.mean,2), fmt(p.p95,2), title(p.slo),
          <span><Status status={p.status}/>{p.reasons.length > 0 && <small className="table-note">{p.reasons.map(title).join(', ')}</small>}</span>,
        ])}/>
        <details className="details"><summary>Assumptions and resource evidence</summary><p>{forecast.capacity_context.candidates.map(title).join(', ') || 'Analytical resource candidate unavailable.'}</p>
          <ul>{[...new Set(forecast.scenario.flatMap(p => [...p.assumptions,...p.limitations]))].map(s => <li key={s}>{s}</li>)}</ul></details>
      </Panel>
    </div></div>
  </>
}

export function Inspector({ catalog, demo, topology, size }: { catalog: Catalog; demo: Demo; topology: string; size: number }) {
  const [example, setExample] = useState('calibration')
  const [kind, setKind] = useState('features')
  const [result, setResult] = useState<Record<string, unknown> | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [source, setSource] = useState('Bundled calibration')
  const [file, setFile] = useState<File | null>(null)
  const token = useRef<AbortController | null>(null)
  const demoKinds: Record<string,string> = { calibration:'features', prediction:'prediction', bootstrap:'bootstrap', structural:'structural', evidence:'evidence', advisor:'advisor' }
  async function inspect(loader: (signal: AbortSignal) => Promise<unknown>, type: string, name: string) {
    token.current?.abort()
    const ctrl = new AbortController(); token.current = ctrl
    setBusy(true); setError(''); setResult(null); setSource(name)
    try {
      const artifact = await loader(ctrl.signal)
      const data = await api<Record<string, unknown>>('/api/inspect', { kind: type, artifact }, ctrl.signal)
      if (!ctrl.signal.aborted) setResult(data)
    } catch (e) { if (!ctrl.signal.aborted) setError((e as Error).message) }
    finally { if (!ctrl.signal.aborted) setBusy(false) }
  }
  function loadExample(value: string) {
    setExample(value)
    void inspect(s => api(`/api/examples/${value === 'calibration' ? `calibration-${topology}-${size}` : value}`, undefined, s), demoKinds[value], value === 'calibration' ? `${demo.label} · ${size} workflows` : catalog.examples[value])
  }
  useEffect(() => { loadExample('calibration'); return () => token.current?.abort() }, [topology, size]) // Current selection resets to its bundled calibration.
  const pick = (e: ChangeEvent<HTMLInputElement>) => { setFile(e.target.files?.[0] ?? null); setError('') }
  function importFile() {
    if (!file) return
    void inspect(async () => { if (file.size > 900_000) throw new Error('Choose a JSON file under 900 KB.'); return JSON.parse(await file.text()) }, kind, file.name)
  }
  const qualification = result?.qualification as { assessments?: {execution: string; qualifications: string[]; measurements: string[]; prediction: {estimator: string; reasons: string[]}}[] } | undefined
  const display = (value: unknown) => value == null ? 'Unavailable' : typeof value === 'string' || typeof value === 'number' ? String(value) : JSON.stringify(value)
  const bootstrap = result?.bootstrap as { requested: number; groups: number; sources: number; failures: number; guards: number; abstentions: number; interpretation: string; metrics: Record<string, { lower: number|null; upper: number|null; valid: number; status: string }> } | undefined
  const structural = result?.structural as { scenarios: number; grid_points: number; crossing: string } | undefined
  const metrics = [['workflow_count','Workflows'],['distinct_workflows','Distinct observations'],['attempts','Attempts'],['timed_attempts','Timed attempts'],['dependency_edges','Dependency edges'],['parallel_joins','Parallel joins'],['branch_decisions','Branch decisions'],['retry_attempts','Retry attempts']]
  return <>
    <div className="page-heading"><div><h1>Trace & evidence inspector</h1><p>Validate AgentLoadLab artifacts and see what their evidence supports.</p></div><Tag tone="teal"><ScanLine size={14}/> Local validation</Tag></div>
    <div className="inspect-layout"><div className="stack">
      <Panel title="Bundled examples"><div className="form"><label className="field">Example<select aria-label="Example" value={example} onChange={e => loadExample(e.target.value)}>{Object.entries(catalog.examples).map(([k,v]) => <option key={k} value={k}>{v}</option>)}</select></label><button onClick={() => loadExample(example)}><RefreshCw size={15}/> Reload bundled example</button></div></Panel>
      <Panel title="Inspect local JSON" note="AgentLoadLab versioned formats · 900 KB maximum"><div className="form">
        <label className="field">Artifact type<select aria-label="Artifact type" value={kind} onChange={e=>setKind(e.target.value)}>{Object.entries({features:'Calibration features',dataset:'Calibration dataset',prediction:'Prediction report',bootstrap:'Bootstrap summary',structural:'Structural findings',evidence:'Evidence report',advisor:'Advisor result'}).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
        <label className="field">Artifact file<input type="file" aria-label="Artifact file" accept=".json,application/json" onChange={pick}/></label>
        <button className="primary" onClick={importFile} disabled={!file || busy}><Upload size={15}/> Validate artifact</button>
        <p className="field-note">Sent only to the local validator. Imported JSON is never executed or used as live forecast input.</p>
      </div></Panel>
    </div><Panel title="Artifact evidence" note={source} aside={result ? <Tag tone="teal">Schema {String(result.schema_version)}</Tag> : undefined}>
      {busy && <div className="empty-copy"><Busy>Validating local artifact…</Busy></div>}{error && <Notice tone="error">{error}</Notice>}
      {result && <div className="inspector-content">
        <div className="artifact-id"><Tag>{title(String(result.kind))}</Tag>{result.origin != null && <Tag>{title(String(result.origin))}</Tag>}{result.regime != null && <Tag tone="blue">{title(String(result.regime))}</Tag>}<code title={String(result.digest)}>{String(result.digest).slice(0,16)}…</code></div>
        {result.workflow_count != null && <><div className="evidence-counts">{metrics.map(([key,name]) => <div key={key}><span>{name}</span><strong>{display(result[key])}</strong></div>)}</div>
          <dl className="detail-list"><dt>Observation window</dt><dd>{fmt(Number(result.window_ns)/1e9,3)} s</dd><dt>Observation cutoff</dt><dd>{fmt(Number(result.cutoff_ns)/1e9,3)} s</dd><dt>Censored workflows</dt><dd>{display(result.censoring)}</dd><dt>Calibration groups</dt><dd>Not part of this artifact</dd></dl>
          <p className="field-note">{String(result.limitation)}</p>
          <details className="details"><summary>Resource declarations</summary><pre>{JSON.stringify(result.declarations,null,2)}</pre></details>
          <details className="details" open><summary>Unidentified evidence</summary>{Array.isArray(result.missing) && result.missing.length ? <ul>{result.missing.map(x=><li key={String(x)}>{title(String(x))}</li>)}</ul> : <p>No additional declaration gaps reported for this projection.</p>}</details>
        </>}
        {bootstrap && <><div className="qualification"><strong>{title(bootstrap.interpretation)}</strong><p>{bootstrap.requested} draws · {bootstrap.sources} source workflows · {bootstrap.groups ? `${bootstrap.groups} calibration groups` : 'Workflow resampling, no group structure'} · {bootstrap.abstentions} abstained · {bootstrap.guards} guarded · {bootstrap.failures} failed</p></div><Table headers={['Metric','Lower','Upper','Valid draws','Status']} rows={Object.entries(bootstrap.metrics).map(([k,v])=>[title(k),fmt(v.lower,3),fmt(v.upper,3),`${v.valid}/${bootstrap.requested}`,title(v.status)])}/></>}
        {structural && <div className="qualification"><strong>Finite hypothetical sensitivity</strong><p>{structural.scenarios} scenarios · {structural.grid_points} operating points · crossing: {title(structural.crossing)}</p><p>Ranges describe the specified declarations rather than measured uncertainty.</p></div>}
        {qualification?.assessments?.map((a,i)=><div className="qualification" key={i}><Status status={a.execution}/><strong>{a.prediction.estimator}</strong><p>{a.prediction.reasons.map(title).join(' · ')}</p><ul>{a.measurements.map(m=><li key={m}>{m}</li>)}</ul></div>)}
        {result.workflow_count == null && <details className="details" open={!qualification}><summary>Validated report fields</summary><pre>{JSON.stringify(result.validated ?? qualification,null,2)}</pre></details>}
      </div>}
      {!busy && !error && !result && <p className="empty-copy">Select a bundled example or JSON artifact.</p>}
    </Panel></div>
  </>
}

export function AdvicePage({ forecast, spec, current, demo, children }: { forecast: Forecast; spec: Scenario; current: number; demo: Demo; children: React.ReactNode }) {
  const [policy, setPolicy] = useState('C3')
  const [headroom, setHeadroom] = useState(15)
  const [maxChange, setMaxChange] = useState(4)
  const [fixed, setFixed] = useState(current)
  const [cooldown, setCooldown] = useState(0)
  const [windows, setWindows] = useState(1)
  const [withhold, setWithhold] = useState(false)
  const [result, setResult] = useState<Advice | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const token = useRef<AbortController | null>(null)
  useEffect(() => { token.current?.abort(); setResult(null); setError(''); setBusy(false); return () => token.current?.abort() }, [spec,current,policy,headroom,maxChange,cooldown,windows,withhold,fixed])
  async function recommend() {
    const c = new AbortController(); token.current = c; setBusy(true); setError('')
    try {
      const grid = ordered([...spec.grid, current])
      const result = await api<Advice>('/api/advise', { scenario: {...spec,grid}, current, policy, headroom_ms: headroom,
        max_change: maxChange, cooldown_ms: cooldown, prior_windows: windows, withhold_tail: withhold, fixed_concurrency: policy === "C0" ? fixed : null }, c.signal)
      if (!c.signal.aborted) setResult(result)
    } catch(e) { if (!c.signal.aborted) setError((e as Error).message) }
    finally { if (!c.signal.aborted) setBusy(false) }
  }
  const preview = current === 8 && policy === "C3" && headroom === 15 && maxChange === 4 && cooldown === 0 && windows === 1 && !withhold && scenarioKey(spec) === scenarioKey(demo.initial.settings) ? demo.initial_advice : undefined
  const displayed = result ?? (!busy && !error ? preview : undefined)
  const last = displayed?.records.at(-1)
  const d = last?.decision
  return <>
    <div className="page-heading"><div><h1>Scaling advisor</h1><p>Evaluate concurrency proposals against declared constraints and available observations.</p></div><Tag tone="amber"><TriangleAlert size={14}/> Experimental advice</Tag></div>
    <Notice tone="warning"><strong>No infrastructure is modified.</strong> Advice requires independent verification. The invoice operational verdict remains <strong>NO-GO</strong>.</Notice>
    <div className="advisor-layout">
      <Panel title="Decision inputs" note={`N=${current} · ${forecast.settings.topology} · nominal synthetic observations`}>
        <div className="form">
          <label className="field">Policy<select aria-label="Policy" value={policy} onChange={e=>setPolicy(e.target.value)}>{['Fixed concurrency','Reactive threshold','AIMD','B3 controlled replay','B4 stochastic','Evidence-aware'].map((p,i)=><option value={`C${i}`} key={p}>C{i} · {p}</option>)}</select></label>
          {policy === "C0" && <label className="field">Fixed target<select value={fixed} onChange={e=>setFixed(Number(e.target.value))}>{ordered([...spec.grid,current]).map(n=><option key={n} value={n}>{n} agents</option>)}</select></label>}
          <div className="field-pair"><label className="field">Headroom (ms)<input type="number" min="0" max="1000" value={headroom} onChange={e=>setHeadroom(Number(e.target.value))}/></label><label className="field">Maximum change<input type="number" min="1" max="16" value={maxChange} onChange={e=>setMaxChange(Number(e.target.value))}/></label></div>
          <div className="field-pair"><label className="field">Cooldown (ms)<input type="number" min="0" max="10000" value={cooldown} onChange={e=>setCooldown(Number(e.target.value))}/></label><label className="field">Observation windows<select value={windows} onChange={e=>setWindows(Number(e.target.value))}><option value={1}>1 window</option><option value={2}>2 windows</option></select></label></div>
          <label className="check"><input type="checkbox" checked={withhold} onChange={e=>setWithhold(e.target.checked)}/> Withhold observed P95</label>
          <p className="field-note">Uses the playground grid, P95 objective and compatible hypothetical declarations. The observed windows use nominal simulation.</p>
          <button className="primary" disabled={busy} onClick={() => void recommend()}>{busy ? <Busy>Evaluating advice…</Busy> : <><Activity size={16}/> Evaluate advice</>}</button>
        </div>
      </Panel>
      <Panel title="Advisory decision" note="Forecast availability and constraints accompany every proposal">
        {error && <Notice tone="error">{error}</Notice>}
        {!d && !error && <div className="advisor-placeholder"><Activity size={26}/><h3>Evaluate the current operating point</h3><p>See a proposal and its supporting evidence, or an explicit reason to abstain.</p></div>}
        {d && <>
          <div className="decision-head"><div className={`decision-symbol ${d.action.toLowerCase()}`}>{d.action==='SCALE_UP'?<ArrowUpRight/>:d.action==='SCALE_DOWN'?<ArrowDownRight/>:d.action==='ABSTAIN'?<TriangleAlert/>:<Minus/>}</div>
            <div><Status status={d.action}/><h3>{d.current} <span>→</span> {d.proposed ?? '—'} agents</h3><p>{d.reasons.map(title).join(' · ')}</p></div></div>
          <div className="advisor-metrics">{[ ['Throughput change', d.throughput_change_per_s, 'workflows/s'], ['P95 change', d.p95_change_ms, 'ms'], ['Cooldown remaining', d.cooldown_remaining_ns / 1e6, 'ms'] ].map(([k,v,u])=><div key={String(k)}><span>{k}</span><strong>{fmt(v as number | null)} <small>{u}</small></strong></div>)}</div>
          <div className="observed-checks">{Object.entries(d.observed_checks).map(([k,v])=><span key={k}>{title(k)} <Status status={v}/></span>)}</div>
          <Table headers={['Agents','Eligibility','Forecast /s','Forecast P95','Constraints / reasons']} rows={d.candidates.map(c=>[c.concurrency,<Status status={c.state}/>,fmt(c.prediction?.throughput_per_s),fmt(c.prediction?.p95_ms),<span>{c.reasons.map(title).join(' · ') || Object.entries(c.checks).map(([k,v])=>`${title(k)} ${v}`).join(' · ') || '—'}{c.evidence_requests.length > 0 && <small className="table-note">{c.evidence_requests.join(' ')}</small>}</span>])}/>
          <details className="details"><summary>Evidence, cooldown and previous decisions</summary><p>Observed P95 {fmt(last.observation.p95_ms)} ms · {d.observation_cohorts.length} eligible windows · {d.forecast_queries} forecast queries</p>
            <ul>{displayed?.records.map((r,i)=><li key={i}>Window {i+1} · {r.decision.action} · {r.decision.reasons.map(title).join(', ')}</li>)}{d.limitations.map(l=><li key={l}>{l}</li>)}</ul></details>
        </>}
      </Panel>
    </div>
    {children}
  </>
}
