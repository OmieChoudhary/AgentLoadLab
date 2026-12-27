import { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Activity, ArrowUpRight, BookOpen, ChevronsLeft, ChevronsRight, GitBranch, LayoutDashboard, Moon, ScanLine, SlidersHorizontal, Sun } from 'lucide-react'
import { api, type Catalog, type Demo, type Forecast, type Page, type Research, type Scenario } from './model'
import { AdvicePage, Inspector, Overview, Playground } from './Pages'
import { ResearchPage, Timeline } from './Research'
import { Workflow } from './Workflow'
import { Busy, Notice, Tag } from './ui'
import './style.css'

const nav = [
  { id:'overview', short:'Overview', name:'Overview', icon:LayoutDashboard },
  { id:'playground', short:'Scale', name:'Scale Playground', icon:SlidersHorizontal },
  { id:'workflow', short:'Workflow', name:'Workflow Explorer', icon:GitBranch },
  { id:'advisor', short:'Advisor', name:'Scaling Advisor', icon:Activity },
  { id:'research', short:'Research', name:'Research & Benchmarks', icon:BookOpen },
  { id:'inspector', short:'Evidence', name:'Trace & Evidence Inspector', icon:ScanLine },
] as const
function readPage(): Page {
  const page=window.location.hash.slice(1)
  return nav.find(n=>n.id===page)?.id ?? 'overview'
}

function App({catalog,research}: {catalog:Catalog;research:Research}) {
  const defaultDemo = catalog.demos[catalog.default]
  const [page,setPage]=useState<Page>(readPage)
  const [compact,setCompact]=useState(false)
  const [light,setLight]=useState(false)
  const [topology,setTopology]=useState(catalog.default)
  const [forecast,setForecast]=useState(defaultDemo.initial)
  const [draft,setDraft]=useState<Scenario>(defaultDemo.initial.settings)
  const [current,setCurrent]=useState(8)
  const [node,setNode]=useState('')
  const [resource,setResource]=useState('')
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const request=useRef<AbortController|null>(null)
  const demo=catalog.demos[topology]
  useEffect(()=>{const transition=()=>setPage(readPage()); window.addEventListener('hashchange',transition); return()=>window.removeEventListener('hashchange',transition)},[])
  useEffect(()=>{document.documentElement.dataset.theme=light?'light':'dark'},[light])
  function navigate(page:Page) { window.location.hash=page; setPage(page); window.scrollTo({top:0}) }
  function install(t:string, selected:Demo) {
    request.current?.abort();setBusy(false);setError('');setTopology(t);setCurrent(8)
    setNode('');setResource('');setForecast(selected.initial);setDraft(selected.initial.settings)
  }
  function update(s:Scenario) {request.current?.abort();setBusy(false);setError('');setDraft(s)}
  async function run(s:Scenario) {
    request.current?.abort()
    const controller=new AbortController();request.current=controller;setBusy(true);setError('')
    try {
      const result=await api<Forecast>('/api/forecast',s,controller.signal)
      if (!controller.signal.aborted) {setForecast(result);setDraft(s);setCurrent(n=>s.grid.includes(n)?n:s.grid[0])}
    } catch(e) {
      if (!controller.signal.aborted) setError((e as Error).message)
    } finally {if (!controller.signal.aborted) setBusy(false)}
  }
  const active=nav.find(n=>n.id===page)!
  const point=forecast.scenario.find(p=>p.n===current)
  return <div className={`shell ${compact?'sidebar-compact':''}`}>
    <a className="skip" href="#main-content" onClick={e=>{e.preventDefault();document.getElementById('main-content')?.focus()}}>Skip to content</a>
    <aside className="sidebar">
      <a className="brand" href="#overview" aria-label="AgentLoadLab home"><img src="/mark.svg" width="33" height="33" alt=""/><span>AgentLoadLab<small>Scaling workspace</small></span></a>
      <div className="sidebar-rule"/>
      <nav aria-label="Main navigation">{nav.map(({id,short,name,icon:Icon})=><a key={id} href={`#${id}`} aria-label={name} title={compact?name:undefined} aria-current={page===id?'page':undefined}><Icon size={18}/><span className="nav-name">{name}</span><span className="nav-short">{short}</span>{page===id && <i/>}</a>)}</nav>
      <div className="sidebar-bottom"><div className="local-status"><span className="lamp"/><span>Local workspace<small>Offline models & evidence</small></span></div><button className="collapse" onClick={()=>setCompact(v=>!v)} aria-label={compact?'Expand sidebar':'Collapse sidebar'}>{compact?<ChevronsRight size={18}/>:<ChevronsLeft size={18}/>}<span>Collapse sidebar</span></button></div>
    </aside>
    <div className="workspace">
      <header className="header"><div className="crumb"><active.icon size={16}/><span>{active.name}</span></div><div className="header-settings">
        <label className="header-select"><span>Workflow</span><select aria-label="Workflow family" value={demo.family} onChange={e=>{const t=Object.keys(catalog.demos).find(k=>catalog.demos[k].family===e.target.value);if(t)install(t,catalog.demos[t])}}>{Object.entries(catalog.families).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
        <label className="header-select"><span>Topology</span><select aria-label="Infrastructure topology" value={topology} onChange={e=>install(e.target.value,catalog.demos[e.target.value])}>{Object.entries(catalog.demos).filter(([,v])=>v.family===demo.family).map(([k,v])=><option key={k} value={k}>{v.label}</option>)}</select></label>
        <span className="header-evidence"><Tag tone={page==='research'?'teal':'blue'}><span className={`lamp ${page==='research'?'':'blue'}`}/>{page==='research'?'Historical evidence':'Synthetic workspace'}</Tag></span>
        <button className="icon-button" onClick={()=>setLight(v=>!v)} aria-label={light?'Use dark theme':'Use light theme'}>{light?<Moon size={17}/>:<Sun size={17}/>}</button>
      </div></header>
      <main id="main-content" tabIndex={-1}>
        {page==='overview' && <Overview demo={demo} forecast={forecast} current={current} setCurrent={setCurrent} graph={n=>{setNode(n??'');navigate('workflow')}} explore={()=>navigate('playground')} advice={()=>navigate('advisor')}/>}
        {page==='playground' && <Playground key={topology} catalog={catalog} demo={demo} draft={draft} update={update} forecast={forecast} current={current} setCurrent={setCurrent} run={s=>void run(s)} reset={()=>install(topology,demo)} cancel={()=>{request.current?.abort();setBusy(false)}} resource={resource} setResource={setResource} error={error} busy={busy}/>}
        {page==='workflow' && <><div className="page-heading"><div><h1>Workflow explorer</h1><p>Inspect configured dependencies, branches and resource declarations.</p></div><button className="primary" onClick={()=>navigate('playground')}>Scale playground <ArrowUpRight size={16}/></button></div><Workflow demo={demo} size={forecast.settings.size} selected={node} onSelect={setNode} point={point} explore={s=>{setResource(s);navigate('playground')}}/></>}
        {page==='advisor' && <AdvicePage spec={draft} current={current} forecast={forecast} demo={demo}><Timeline research={research} catalog={catalog}/></AdvicePage>}
        {page==='research' && <ResearchPage research={research} catalog={catalog}/>}
        {page==='inspector' && <Inspector catalog={catalog} demo={demo} topology={topology} size={draft.size}/>}
      </main>
    </div>
  </div>
}

const root=createRoot(document.getElementById('root')!)
function launch() {
  root.render(<div className="startup"><img src="/mark.svg" alt="" width="40"/><h1>AgentLoadLab</h1><Busy>Loading bundled models and evidence…</Busy></div>)
  void Promise.all([api<Catalog>('/api/bootstrap'),api<Research>('/api/studies')]).then(([catalog,research])=>root.render(<App catalog={catalog} research={research}/>)).catch(e=>root.render(<div className="startup"><h1>AgentLoadLab</h1><Notice tone="error">{(e as Error).message}</Notice><button onClick={launch}>Retry</button></div>))
}
launch()
