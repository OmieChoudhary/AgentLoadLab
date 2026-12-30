import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { ArrowRight, ArrowUpRight, Check, Github, Menu, Play, X } from 'lucide-react'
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
import { Preview } from './Preview'
import { Product, Decisions, Partners, Resources, FooterLinks, docs, repo } from './Product'
import { Playground } from './Playground'
import { Contact } from './Contact'
import './site.css'

const base = import.meta.env.BASE_URL
const quickStart = `git clone ${repo}.git
cd AgentLoadLab
uv sync --locked
uv run agentloadlab dashboard`

function Brand() {
  return (
    <picture className="brand">
      <source media="(max-width: 359px)" srcSet={base + 'favicon.svg'} />
      <img src={base + 'scaleahead-ai.svg'} width="200" height="37" alt="ScaleAhead AI" />
    </picture>
  )
}

function Header() {
  const [open, setOpen] = useState(false)
  return (
    <header
      onKeyDown={(e) => {
        if (e.key === 'Escape' && open) {
          setOpen(false)
          document.querySelector<HTMLButtonElement>('.mobile')?.focus()
        }
      }}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false)
      }}
    >
      <div className="wrap nav">
        <a href="#" onClick={() => setOpen(false)} aria-label="ScaleAhead AI home">
          <Brand />
        </a>
        <button
          className="mobile"
          aria-controls="navigation"
          aria-label="Menu"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
        >
          {open ? <X /> : <Menu />}
        </button>
        <nav id="navigation" className={open ? 'open' : ''} aria-label="Main" onClick={() => setOpen(false)}>
          {Object.entries({
            Product: 'product',
            Playground: 'playground',
            'Use Cases': 'use-cases',
            Research: 'research',
            'Open Source': 'documentation',
            About: 'about',
          }).map(([name, id]) => (
            <a key={name} href={'#' + id}>
              {name}
            </a>
          ))}
        </nav>
        <a className="primary pilot" href="?inquiry=pilot#contact" onClick={() => setOpen(false)}>
          Discuss a Pilot <ArrowUpRight size={16} />
        </a>
      </div>
    </header>
  )
}

function operation(id: string) {
  return ['db', 'erp', 'crm', 'api', 'llm'].includes(id) ? id.toUpperCase() : title(id)
}
function WorkflowSection({ demo, workers }: { demo: Topology; workers: number }) {
  const { nodes } = demo.configuration.workflow
  const [overview, setOverview] = useState(false)
  const [selected, setSelected] = useState(
    nodes.find((n) => n.service === demo.service)?.node_id ?? nodes[0].node_id,
  )
  useEffect(() => {
    const target = document.querySelector<SVGGElement>('#workflows .picked')
    const viewport = target?.closest('.graph-shell')
    if (target && viewport && viewport.scrollWidth > viewport.clientWidth) {
      const box = target.getBoundingClientRect()
      viewport.scrollLeft +=
        box.left - viewport.getBoundingClientRect().left + (box.width - viewport.clientWidth) / 2
    }
  }, [selected, overview])
  const node = nodes.find((n) => n.node_id === selected)!
  const service = demo.configuration.simulation.services.find((s) => s.service_id === node.service)
  return (
    <section id="workflows">
      <div className="kicker">Workflow explorer</div>
      <h2>Follow a request through the workflow</h2>
      <p>
        {demo.label} · Select a step to inspect its dependencies. Paths can split for parallel work. Dashed
        edges mark conditional paths.
      </p>
      <p className="swipe">Scroll sideways to follow dependencies or choose a step below.</p>
      <div className="network">
        <div className={overview ? 'scroll overview' : 'scroll'}>
          <button className="mapMode" aria-pressed={overview} onClick={() => setOverview(!overview)}>
            {overview ? 'Enlarge steps' : 'Fit full workflow'}
          </button>
          <Graph key={String(overview)} demo={demo} selected={selected} onSelect={setSelected} />
        </div>
        <aside aria-live="polite">
          <label>
            Workflow step
            <select value={selected} onChange={(e) => setSelected(e.target.value)}>
              {nodes.map((n) => (
                <option key={n.node_id} value={n.node_id}>
                  {operation(n.node_id)}
                </option>
              ))}
            </select>
          </label>
          <dl>
            <dt>Depends on</dt>
            <dd>{node.depends_on.map(operation).join(', ') || 'Entry step'}</dd>
            <dt>Execution</dt>
            <dd>{node.branch_rule ? 'Conditional · ' + title(node.branch_rule) : 'When ready'}</dd>
            <dt>Retry policy</dt>
            <dd>
              {node.retry.max_retries
                ? node.retry.max_retries + ' retries · ' + node.retry.backoff_ms + ' ms backoff'
                : 'No retries'}
            </dd>
            {service && (
              <>
                <dt>Service</dt>
                <dd>{operation(service.service_id)}</dd>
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
      <div className="guide">
        <p>
          <strong>Logical agents</strong> each run a workflow. A single agent may issue several backend
          requests at once, or none while it waits.
        </p>
        <p>
          <strong>Service workers</strong> handle requests. When workers are busy, requests queue. Multiple
          services can also share a pool of permits.
        </p>
        <p>
          <strong>Dependencies</strong> determine what runs next. Faster inference can shift the constraint to
          a downstream service. All timings here are model inputs.
        </p>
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
      <div className="kicker">Research</div>
      <h2>We compare forecasts with separate localhost measurements.</h2>
      <p>
        Toolkit coverage across three workflow families and seven infrastructure topologies includes 336
        precomputed points. 333 have numerical forecasts and three are withheld.
      </p>
      <h3>When 32 milliseconds changed the decision</h3>
      <p>
        Historical synthetic localhost experiment · Invoice ERP · 24 agents. Separate from the eight-agent
        playground and its illustrative 180 ms objective.
      </p>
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
            {method} underestimated P95 by {(measured - prediction).toFixed(2)} ms. Both B3 and B4 predicted a
            pass against the registered 250 ms limit. Measured P95 exceeded it by{' '}
            {(measured - limit).toFixed(1)} ms.
          </p>
          <p>
            Both methods missed the first tested violation in all three invoice configurations. Production
            capacity accuracy and autonomous scaling safety remain unestablished.
          </p>
        </div>
      </div>
      <h3 className="published">Four published experimental studies</h3>
      <div className="studies">
        {study.reports.map((s) => (
          <article key={s.document}>
            <a href={docs + 'research/' + s.document + '.md'}>
              {s.title} <ArrowUpRight size={17} />
            </a>
            <p>{s.design}</p>
            {s.document === 'GENERALIZATION_RESULTS' && (
              <p>
                In this study, controlled B4 took about 20× as long as controlled B3 across serial
                forecast queries (70.09 s versus 3.48 s).
              </p>
            )}
          </article>
        ))}
      </div>
      <Resources />
    </section>
  )
}

// Mounted only by the visitor's Play action. Keep the ref stable across scenario edits.
function playDemo(video: HTMLVideoElement | null) {
  if (video)
    void video.play().catch(() => {
      /* Native controls remain available. */
    })
}
function Walkthrough() {
  const [started, setStarted] = useState(false)
  if (started)
    return (
      <video
        controls
        ref={playDemo}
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
  const active = selection ?? initial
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
              <div className="kicker">For AI platform and infrastructure teams</div>
              <h1>
                Your AI agent works.
                <br />
                <span>Will it work at scale?</span>
              </h1>
              <p>
                Forecast throughput and P95 latency for synthetic agent workflows. Choose which worker counts
                to validate in your next load test.
              </p>
              <div className="actions">
                <a className="primary" href="#playground">
                  Try the interactive playground <ArrowRight />
                </a>
                <a href="#design-partners">How pilots work</a>
              </div>
              <a className="watch" href="#demo">
                <Play size={15} fill="currentColor" /> Watch demo · 1:25
              </a>
            </div>
            <Preview matrix={matrix} selection={active} change={change} />
          </div>
          <div className="proof">
            <a href={repo}>
              <Github size={18} /> AgentLoadLab · Open-source engine <ArrowUpRight size={15} />
            </a>
            <span>
              <Check /> No installation for the browser demo
            </span>
            <span>
              <Check /> No API keys
            </span>
          </div>
        </div>
        <div className="wrap content">
          <Product matrix={matrix} />
          {selection ? (
            <Playground matrix={matrix} selection={selection} onChange={change} />
          ) : (
            <section id="playground">
              <h2>Unsupported scenario</h2>
              <p>This link is outside the published grid.</p>
              <button className="primary" onClick={() => change(initial)}>
                Restore default scenario
              </button>
            </section>
          )}
          <Decisions />
          <WorkflowSection
            key={active.topology}
            demo={matrix.demos[active.topology]}
            workers={active.workers}
          />
          <section id="demo">
            <div>
              <h2>Watch the walkthrough</h2>
              <p>
                Follow an invoice through a shared inference worker, change capacity and see where a separate
                forecast missed a latency target.
              </p>
              <p>85 seconds · Captioned · Silent</p>
              <a href={docs + 'README.md#explore-a-capacity-change'}>Read the example on GitHub ↗</a>
              <p>
                <a href={base + 'AgentLoadLab-demo-captioned.mp4'}>Open captioned MP4 ↗</a>
              </p>
            </div>
            <Walkthrough />
          </section>
          <Evidence study={matrix.research} />
          <section id="documentation">
            <div className="kicker">Open source · Apache-2.0</div>
            <h2>AgentLoadLab powers ScaleAhead AI.</h2>
            <p>
              Explore all five estimators and custom settings with Git, Python 3.12 and uv. Rebuild
              summaries from published data or contribute examples and tests. Re-scoring historical results
              requires raw runs outside this checkout. Bundled examples require no API keys.
            </p>
            <div className="links">
              <a href={repo}>GitHub repository ↗</a>
              <a href={docs + 'README.md#quick-start'}>Installation ↗</a>
              <a href={repo + '/issues'}>Issues ↗</a>
              <a href={repo + '/releases'}>Releases ↗</a>
            </div>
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
          <Partners />
          <Contact />
        </div>
      </main>
      <footer className="wrap">
        <div className="brandRow">
          <a href="#" aria-label="ScaleAhead AI home">
            <img src={base + 'scaleahead-ai.svg'} width="200" height="37" alt="ScaleAhead AI" />
          </a>
          <a href={base + 'scaleahead-ai-brand-kit.zip'} download>Download brand kit (ZIP)</a>
        </div>
        <FooterLinks />
        <p>ScaleAhead AI uses AgentLoadLab, an open-source research toolkit.</p>
        <div className="links">
          <strong>AgentLoadLab v{matrix.engine}</strong>
          <a href={base + 'LICENSE'}>Apache 2.0</a>
          <a href={base + 'NOTICE'}>Notice</a>
          <a href={base + 'THIRD_PARTY_LICENSES.txt'}>Third-party licenses</a>
        </div>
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
