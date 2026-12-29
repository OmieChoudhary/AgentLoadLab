import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { ArrowRight, ArrowUpRight, BookOpen, GitFork, Github, Menu, Play, X } from 'lucide-react'
import { Graph } from '../Workflow'
import { title } from '../model'
import {
  initial,
  loadMatrix,
  readSelection,
  scenarioUrl,
  type Matrix,
  type Selection,
  type Topology,
} from './provider'
import { Infrastructure } from './Infrastructure'
import { Playground } from './Playground'
import './site.css'

const repo = 'https://github.com/OmieChoudhary/AgentLoadLab'
const docs = repo + '/blob/main/'
const base = import.meta.env.BASE_URL
const quickStart = `git clone ${repo}.git
cd AgentLoadLab
uv sync --locked
uv run agentloadlab dashboard`

function Header() {
  const [open, setOpen] = useState(false)
  return (
    <header>
      <div className="wrap nav">
        <a href="#" className="brand">
          <img src={base + 'mark.svg'} width="35" height="35" alt="" />
          AgentLoadLab
        </a>
        <nav className={open ? 'open' : ''} aria-label="Main" onClick={() => setOpen(false)}>
          {['Playground', 'Workflows', 'Demo', 'Research', 'Documentation'].map((name) => (
            <a key={name} href={'#' + name.toLowerCase()}>
              {name}
            </a>
          ))}
        </nav>
        <a className="github" href={repo}>
          <Github size={18} />
          GitHub <ArrowUpRight size={15} />
        </a>
        <button className="mobile" aria-label="Menu" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? <X /> : <Menu />}
        </button>
      </div>
    </header>
  )
}

function WorkflowSection({ demo, workers }: { demo: Topology; workers: number }) {
  const { nodes } = demo.configuration.workflow
  const [selected, setSelected] = useState(
    nodes.find((n) => n.service === demo.service)?.node_id ?? nodes[0].node_id,
  )
  const node = nodes.find((n) => n.node_id === selected)!
  const service = demo.configuration.simulation.services.find((s) => s.service_id === node.service)
  return (
    <section id="workflows">
      <h2>
        <GitFork />
        Workflow dependencies
      </h2>
      <p>{demo.label} · Select a step to inspect its prerequisites and resource assumptions.</p>
      <div className="network">
        <div className="scroll">
          <Graph demo={demo} selected={selected} onSelect={setSelected} />
        </div>
        <aside aria-live="polite">
          <label>
            Workflow step
            <select value={selected} onChange={(e) => setSelected(e.target.value)}>
              {nodes.map((n) => (
                <option key={n.node_id} value={n.node_id}>
                  {title(n.node_id)}
                </option>
              ))}
            </select>
          </label>
          <dl>
            <dt>Depends on</dt>
            <dd>{node.depends_on.map(title).join(', ') || 'Entry step'}</dd>
            <dt>Execution</dt>
            <dd>{node.branch_rule ? 'Conditional' : 'When ready'}</dd>
            {service && (
              <>
                <dt>Service</dt>
                <dd>{title(service.service_id)}</dd>
                <dt>Scenario workers</dt>
                <dd>{service.service_id === demo.service ? workers : service.worker_count}</dd>
                <dt>Intrinsic hold</dt>
                <dd>{service.service_time_ms} ms</dd>
                <dt>Shared pool</dt>
                <dd>{service.shared_pool ?? 'None'}</dd>
              </>
            )}
          </dl>
        </aside>
      </div>
    </section>
  )
}

function Evidence({ study }: { study: Matrix['research'] }) {
  const [method, setMethod] = useState<'B3' | 'B4'>('B3')
  const prediction = study.forecasts[method]
  const measured = study.measured
  const limit = 250
  return (
    <section id="research">
      <h2>
        <BookOpen />
        When 32 ms changes the decision
      </h2>
      <p>Independent synthetic localhost study · Invoice ERP · 24 agents</p>
      <div className="finding">
        <div>
          <div className="actions">
            {(['B3', 'B4'] as const).map((m) => (
              <button key={m} aria-pressed={method === m} onClick={() => setMethod(m)}>
                {m === 'B3' ? 'B3 replay' : 'B4 simulation'}
              </button>
            ))}
          </div>
          <div className="bars" aria-live="polite">
            {[
              [method + ' forecast', prediction],
              ['Measured P95', measured],
            ].map(([label, value]) => (
              <div key={label}>
                <strong>
                  {label} · {Number(value).toFixed(1)} ms
                </strong>
                <div className="track">
                  <div style={{ width: Number(value) / 3 + '%' }} />
                </div>
              </div>
            ))}
            <span style={{ left: limit / 3 + '%' }}>250 ms limit</span>
          </div>
        </div>
        <div>
          <h3>Operational verdict · {study.verdict}</h3>
          <p>
            {method} underestimated P95 by {(measured - prediction).toFixed(2)} ms. The forecast passed the
            registered 250 ms latency limit. The measurement exceeded it.
          </p>
          <p>
            Both methods missed the first tested violation in all three invoice configurations. Production
            capacity accuracy and autonomous scaling safety remain unestablished.
          </p>
        </div>
      </div>
      <div className="studies">
        {study.reports.map((s) => (
          <article key={s.document}>
            <a href={docs + 'research/' + s.document + '.md'}>
              {s.title} <ArrowUpRight size={17} />
            </a>
            <p>{s.design}</p>
          </article>
        ))}
      </div>
    </section>
  )
}

function Walkthrough() {
  const [started, setStarted] = useState(false)
  if (started)
    return (
      <video
        controls
        autoPlay
        playsInline
        aria-label="AgentLoadLab captioned dashboard walkthrough"
        src={base + 'AgentLoadLab-demo-captioned.mp4'}
      />
    )
  return (
    <button className="poster" aria-label="Play captioned demo" onClick={() => setStarted(true)}>
      <img loading="lazy" src={base + 'dashboard-scenario.png'} alt="" />
      <Play fill="currentColor" aria-hidden="true" />
    </button>
  )
}

function Site({ matrix }: { matrix: Matrix }) {
  const [selection, setSelection] = useState(() => readSelection(matrix, location.search))
  useEffect(() => {
    const back = () => setSelection(readSelection(matrix, location.search))
    window.addEventListener('popstate', back)
    const id = location.hash.slice(1)
    if (id) document.getElementById(id)?.scrollIntoView()
    return () => window.removeEventListener('popstate', back)
  }, [matrix])
  function change(s: Selection) {
    history.replaceState(null, '', scenarioUrl(s))
    setSelection(s)
  }
  return (
    <>
      <a className="skip" href="#playground">
        Skip to playground
      </a>
      <Header />
      <main>
        <div className="hero">
          <div className="wrap">
            <div className="intro">
              <h1>
                Forecast how your
                <br />
                <span>AI agents scale.</span>
              </h1>
              <p>
                See how worker limits and shared resources affect throughput and latency before you run a load
                test.
              </p>
              <div className="actions">
                <a className="primary" href="#playground">
                  Try playground <ArrowRight />
                </a>
                <a className="watch" href="#demo">
                  <Play fill="currentColor" />
                  Watch demo <span>1:25</span>
                </a>
              </div>
            </div>
            <Infrastructure />
          </div>
        </div>
        <div className="wrap content">
          {selection ? (
            <>
              <Playground matrix={matrix} selection={selection} onChange={change} />
              <WorkflowSection
                key={selection.topology}
                demo={matrix.demos[selection.topology]}
                workers={selection.workers}
              />
            </>
          ) : (
            <section id="playground">
              <h2>Unsupported scenario</h2>
              <p>This link is outside the published grid.</p>
              <button className="primary" onClick={() => change(initial)}>
                Restore default scenario
              </button>
            </section>
          )}
          <section id="demo">
            <div>
              <h2>Watch the walkthrough</h2>
              <p>
                Follow an invoice through a shared inference worker, change capacity and see where a separate
                forecast missed a latency target.
              </p>
              <p>85 seconds · Captioned · Silent</p>
              <a href={docs + 'README.md#explore-a-capacity-change'}>Read the example on GitHub ↗</a>
            </div>
            <Walkthrough />
          </section>
          <Evidence study={matrix.research} />
          <section id="documentation">
            <h2>Run AgentLoadLab locally</h2>
            <p>
              Explore all five estimators and custom settings with Git, Python 3.12 and uv. Bundled examples
              require no API keys.
            </p>
            <pre tabIndex={0}>
              <code>{quickStart}</code>
            </pre>
            <div className="links">
              {[
                ['Dashboard guide', 'docs/DASHBOARD.md'],
                ['Prediction CLI', 'docs/PREDICTION_CLI.md'],
                ['Research on GitHub', 'docs/RESEARCH.md'],
                ['Contribute', 'CONTRIBUTING.md'],
              ].map(([name, path]) => (
                <a key={path} href={docs + path}>
                  {name} ↗
                </a>
              ))}
            </div>
          </section>
        </div>
      </main>
      <footer className="wrap links">
        <strong>AgentLoadLab v{matrix.engine}</strong>
        <a href={base + 'LICENSE'}>Apache 2.0</a>
        <a href={base + 'NOTICE'}>Notice</a>
        <a href={base + 'THIRD_PARTY_LICENSES.txt'}>Third-party licenses</a>
      </footer>
    </>
  )
}

const root = createRoot(document.getElementById('root')!)
loadMatrix()
  .then((matrix) => root.render(<Site matrix={matrix} />))
  .catch(() =>
    root.render(
      <p role="alert">
        Forecast data could not load. <a href={location.href}>Retry</a> or <a href={repo}>open GitHub</a>.
      </p>,
    ),
  )
