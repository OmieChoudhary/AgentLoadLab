import { useState } from 'react'
import { ArrowUpRight, BarChart3, BookOpen, GitCompareArrows } from 'lucide-react'
import { CartesianGrid, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from 'recharts'
import { fmt, title, type Catalog, type Research, type StudyMetric } from './model'
import { Chart, Notice, Panel, Status, Table, Tag, colors } from './ui'

export function Timeline({ research, catalog }: { research: Research; catalog: Catalog }) {
  const [topology, setTopology] = useState('support-api')
  const [block, setBlock] = useState(1)
  const [policy, setPolicy] = useState('C3')
  const data = research.windows.filter(r => r.topology === topology && r.block === block && r.policy === policy).sort((a,b) => a.epoch - b.epoch)
  const chart = data.map(r=>({n:r.epoch, current:r.current, throughput:r.throughput, p95:r.p95_ms}))
  const regions = ['Nominal','Reduced','Restored'].map((name,i)=>({name,from:2*i,to:2*i+2,color:[colors[0],colors[2],colors[1]][i]}))
  return <Panel title="Recorded controller trajectories" note="Independent synthetic localhost measurements · compare recorded policies">
    <div className="filters">
      <label className="field">Topology<select value={topology} onChange={e=>setTopology(e.target.value)}>{[...new Set(research.windows.map(r=>r.topology))].map(t=><option key={t} value={t}>{catalog.families[catalog.demos[t]?.family]} · {catalog.demos[t]?.label ?? title(t)}</option>)}</select></label>
      <label className="field">Policy<select value={policy} onChange={e=>setPolicy(e.target.value)}>{['C0','C1','C3','C4','C5'].map(p=><option key={p}>{p}</option>)}</select></label>
      <label className="field">Seed block<select value={block} onChange={e=>setBlock(Number(e.target.value))}><option value={1}>1</option><option value={2}>2</option></select></label>
    </div>
    <div className="timeline-charts">{([['current','Configured agents','agents'],['throughput','Successful throughput','workflows/s'],['p95','Measured P95','ms']] as const).map(([key,label,unit],i)=>
      <div key={key}><h3>{label}</h3><Chart data={chart} series={[{key,name:label,color:colors[i]}]} unit={unit} xLabel="Epoch" sync="controller-trajectory" height={165} regions={regions} refValue={key==='p95'?180:undefined}/></div>
    )}</div>
    <Table caption="Recorded decisions and observed outcomes" headers={['Epoch','Capacity regime','Configured N','Advice','Next proposal','Throughput /s','P95 ms','Violation','Reason']} rows={data.map(r=>[r.epoch,title(r.regime),r.current,<Status status={r.action}/>,r.proposed ?? '—',fmt(r.throughput),fmt(r.p95_ms),r.violation==null?'Unavailable':r.violation?<Tag tone="red">Violation</Tag>:<Tag tone="teal">No violation</Tag>,r.reasons.map(title).join(' · ')])}/>
    <p className="panel-footnote">Each row records an observation, then its advisory decision. The final proposal has no subsequent measurement. The 180 ms line is the registered synthetic criterion.</p>
  </Panel>
}

export function ResearchPage({ research, catalog }: { research: Research; catalog: Catalog }) {
  const [id,setId] = useState('followup')
  const [family,setFamily] = useState('')
  const [topology,setTopology] = useState('')
  const [method,setMethod] = useState('')
  const [size,setSize] = useState('25')
  const [operating,setOperating] = useState('')
  const [metric,setMetric] = useState<'throughput'|'p95'>('throughput')
  const study = research.studies.find(s=>s.id===id) ?? research.studies[0]
  const topologies = [...new Set((study.points ?? study.workload_policies ?? []).map(p=>p.topology).filter((t): t is string=>!!t))]
  const families = [...new Set(topologies.map(t=>catalog.demos[t]?.family).filter(Boolean))]
  const pts = (study.points ?? []).filter(p=>(!family || catalog.demos[p.topology]?.family === family) && (!topology || p.topology===topology))
  const scope = topology || [...new Set(pts.map(p=>p.topology))][0]
  const metrics = (study.metrics ?? []).filter(r=> (
    topology ? r.topology===topology : family && id==='generalization' ? r.family===family : !r.topology && !r.family
  ) && (!method || r.method===method) && (size==='' || r.size===null || r.size===Number(size)))
  const availableSizes = [...new Set((study.metrics ?? []).map(r=>r.size).filter((s):s is number=>s!=null))].sort((a,b)=>a-b)
  const useCurve = pts.filter(p=>p.topology===scope && (!operating || p.n===Number(operating)))
  const canOverlay = size==='' || size==='25'
  const series = [
    {key:'measured',name:'Measured B6',color:colors[1]},
    ...(!canOverlay ? [] : ['B0','B2','B3','B4'].filter(m=>(!method||m===method) && useCurve.some(r=>r.predictions[`${m}_${m==='B0'?'black':'gray'}`]?.[metric]!=null)).map((m,i)=>({key:m,name:`${m} forecast`,color:[colors[0],colors[2],colors[3],'#ff8ba9'][i],dash:'4 3'}))),
  ]
  const curveData=useCurve.map(p=>({n:p.n,measured:metric==='throughput'?p.measured:p.measured_p95,...Object.fromEntries(series.slice(1).map(s=>[s.key,p.predictions[`${s.key}_${s.key==='B0'?'black':'gray'}`]?.[metric] ?? null]))}))
  const controllerRows = (topology || family) ? (study.workload_policies ?? []).filter(r => (!topology || r.topology === topology) && (!family || catalog.demos[r.topology ?? ""]?.family === family)) : study.policies ?? []
  const selectedPolicies = controllerRows.filter(r=>!method || r.policy===method)
  return <>
    <div className="page-heading"><div><h1>Research & benchmarks</h1><p>Explore four independent studies and their measured reference outcomes.</p></div><Tag tone="teal"><BookOpen size={14}/> Verified compact reports</Tag></div>
    <div className="study-tabs" aria-label="Research study">{research.studies.map(s=><button key={s.id} aria-pressed={s.id===id} onClick={()=>{setId(s.id);setFamily('');setTopology('');setMethod('');setOperating('');setSize(s.id==='controller'?'':'25')}}>{s.title}</button>)}</div>
    <Panel title={study.title} note={study.question} aside={<a className="text-button" href={`/api/documents/${study.document}`} target="_blank" rel="noreferrer">Study report <ArrowUpRight size={15}/></a>}>
      <div className="study-summary"><p>{study.design}</p><div className="study-numbers"><div><span>Calibration collections</span><strong>{study.calibrations}</strong></div><div><span>{study.id==='controller'?'Policy windows':'Reference runs'}</span><strong>{study.references}</strong></div><div><span>Evidence</span><strong className="measured-text">Measured local</strong></div></div>
      {study.verdict && <Notice tone="error"><strong>Registered operational verdict · {study.verdict}</strong>{study.matrix && <> · {study.matrix.false_safe} false-safe decisions among {study.matrix.evaluable_predicted_passes} evaluable predicted passes.</>}</Notice>}</div>
    </Panel>
    <div className="filters panel">
      {families.length>1 && <label className="field">Workflow family<select value={family} onChange={e=>{setFamily(e.target.value);setTopology('');setOperating('')}}><option value="">All families</option>{families.map(f=><option key={f} value={f}>{catalog.families[f]}</option>)}</select></label>}
      <label className="field">Infrastructure topology<select value={topology} onChange={e=>{setTopology(e.target.value);setOperating('')}}><option value="">All topologies</option>{topologies.filter(t=>!family||catalog.demos[t]?.family===family).map(t=><option key={t} value={t}>{catalog.demos[t]?.label??title(t)}</option>)}</select></label>
      <label className="field">{study.id==='controller'?'Policy':'Estimator'}<select value={method} onChange={e=>setMethod(e.target.value)}><option value="">All</option>{[...new Set(study.id==='controller' ? controllerRows.map(r=>r.policy) : (study.metrics??[]).map(m=>m.method))].map(m=><option key={m}>{m}</option>)}</select></label>
      {availableSizes.length>0 && <label className="field">Calibration size<select value={size} onChange={e=>setSize(e.target.value)}><option value="">All sizes</option>{availableSizes.map(n=><option key={n} value={n}>{n} workflows</option>)}</select></label>}
      {pts.length>0 && <label className="field">Operating point<select value={operating} onChange={e=>setOperating(e.target.value)}><option value="">All points</option>{[...new Set(pts.filter(p=>p.topology===scope).map(p=>p.n))].sort((a,b)=>a-b).map(n=><option key={n} value={n}>N={n}</option>)}</select></label>}
    </div>
    {study.id==='controller' ? <>
      <Panel title="Controller policy trade-offs" note="Observed successful work, configured concurrency and whole-window constraint violations">
        <Table headers={['Policy','Throughput /s','Mean agents','Violating windows','False-safe / eligible','Abstentions','Decision compute (s)']} rows={selectedPolicies.map(r=>[r.policy,fmt(r.throughput_per_s,2),fmt(r.average_configured_concurrency,2),`${r.violation_windows}/${r.slo_evaluable_windows}`,r.predicted_passes_evaluable?`${r.false_safe}/${r.predicted_passes_evaluable}`:'—',r.abstentions,fmt(r.decision_seconds,3)])}/>
      </Panel><Timeline research={research} catalog={catalog}/>
    </> : <>
      <div className="chart-grid">
        <Panel title={metric === "throughput" ? "Measured vs. forecast throughput" : "Measured vs. forecast P95 latency"} aside={<select aria-label="Chart metric" value={metric} onChange={e=>setMetric(e.target.value as "throughput"|"p95")}><option value="throughput">Throughput</option><option value="p95">P95 latency</option></select>} note={scope ? `Operating points · ${catalog.demos[scope]?.label ?? scope}`:'No matching topology'}>
          <Chart data={curveData} series={series} unit={metric==='p95'?'ms':'workflows/s'}/>
          {!canOverlay && <p className="panel-footnote">The compact operating-point forecasts use size 25 or exhaustive B0 exposure. Other sizes are available in the accuracy table.</p>}
        </Panel>
        <Panel title="Accuracy vs. compute" note="Absolute throughput error and recorded estimator time">
          {metrics.some(m=>m.mae!=null && m.seconds!=null)?<div className="scatter" role="group" aria-label="Accuracy versus computation">
            <ResponsiveContainer width="100%" height={235} minWidth={0}><ScatterChart margin={{left:4,right:20,top:15,bottom:25}} accessibilityLayer>
              <CartesianGrid stroke="var(--grid)" strokeDasharray="3 4"/><XAxis type="number" dataKey="seconds" name="Compute" unit=" s" stroke="var(--axis)" tick={{fontSize:10}} label={{value:'Recorded compute (s)',position:'bottom',fontSize:10,fill:'var(--muted)'}}/>
              <YAxis type="number" dataKey="mae" name="Throughput MAE" unit=" /s" stroke="var(--axis)" width={50} tick={{fontSize:10}}/>
              <Tooltip contentStyle={{background:'var(--raised)',borderColor:'var(--line)'}} formatter={v=>fmt(Number(v),3)}/>
              {[...new Set(metrics.map(m=>m.method))].map((m,i)=><Scatter key={m} name={m} data={metrics.filter(r=>r.method===m&&r.mae!=null&&r.seconds!=null)} fill={colors[i%colors.length]} isAnimationActive={false}/>)}
            </ScatterChart></ResponsiveContainer>
          </div>:<div className="chart-empty"><BarChart3 size={23}/><p>No paired error and compute summary at this filter.</p></div>}
        </Panel>
      </div>
      <Panel title="Forecast accuracy & eligibility" note="Registered summary scope · point selection filters the operating-point chart only" aside={<Tag><GitCompareArrows size={14}/> Matched reference comparisons</Tag>}>
        <Table headers={['Estimator','Regime','Calibration','Throughput MAE /s','Mean MAE (ms)','P95 MAE (ms)','Signed P95 bias (ms)','P95 below reference','Available / queries','Compute (s)']} rows={metrics.map((m:StudyMetric)=>[
          m.method,m.regime,m.size??'Exhaustive',fmt(m.mae,2),fmt(m.mean_mae,2),fmt(m.p95_mae,2),fmt(m.p95_bias,2),
          m.under!=null&&m.tail_count?`${m.under}/${m.tail_count}`:'—',m.available!=null&&m.queries!=null?`${m.available}/${m.queries}`:'—',fmt(m.seconds,3),
        ])}/>
        {!metrics.length&&<p className="empty-copy">No compact summary for these filters.</p>}
      </Panel>
      {study.matrix && <Panel title="Operational decision matrix" note="Registered comparison over the full study grid">
        <Table headers={['Predicted outcome','Measured pass','Measured fail','Unresolved']} rows={['pass','fail','unknown'].map(s=>[title(s),...['pass','fail','unknown'].map(t=>study.matrix?.counts[`${s}/${t}`]??'—')])}/>
      </Panel>}
      {useCurve.length>0 && <Panel title="Operating-point evidence" note={catalog.demos[scope]?.label??scope}><Table headers={['Agents','Measured throughput /s','Measured P95 (ms)',...series.slice(1).map(s=>s.name+' /s')]} rows={useCurve.map(r=>[r.n,fmt(r.measured,2),fmt(r.measured_p95,2),...series.slice(1).map(s=>fmt(r.predictions[`${s.key}_${s.key==='B0'?'black':'gray'}`]?.throughput,2))])}/></Panel>}
    </>}
    <Panel title="Reproduce the offline scoring" note="Requires the original saved research run artifacts. The dashboard itself uses only the bundled compact tables."><pre className="command">{study.command}</pre><p className="panel-footnote mono">Study identity · {study.identity}</p></Panel>
  </>
}
