import { useState } from 'react'
import {
  ArrowRight,
  ArrowUpRight,
  ChartNoAxesCombined,
  GitPullRequest,
  Server,
  Workflow,
  SlidersHorizontal,
  ListChecks,
  Github,
} from 'lucide-react'
import { compare, initial, scenarioUrl, type Matrix } from './provider'

export const profile = 'https://github.com/OmieChoudhary'
export const repo = profile + '/AgentLoadLab'
export const docs = repo + '/blob/main/'
const reproduce = docs + 'docs/RESEARCH.md#what-you-can-reproduce-from-a-checkout'
const method = docs + 'docs/MATHEMATICAL_MODEL.md'
const example = (topology: string, agents: number, workers: number, hash = 'playground') => {
  const url = scenarioUrl({ topology, agents, workers })
  url.hash = hash
  return url.href
}

export function Product({ matrix }: { matrix: Matrix }) {
  const start = compare(matrix, initial).current.base
  const doubled = compare(matrix, { ...initial, agents: initial.agents * 2 }).current.base
  return (
    <>
      <section className="problem split">
        <div>
          <div className="kicker">The scaling problem</div>
          <h2>Where do agents start to slow down?</h2>
          <p>
            One agent can call a model several times, retrieve documents, run tools in parallel and retry
            failed requests. At scale, those requests compete for the same workers.
          </p>
          <div className="example">
            <strong>Invoice replay · One inference worker</strong>
            <p>
              Doubling the load from {start.n} to {doubled.n} agents changes predicted P95 latency from{' '}
              {start.p95} to {doubled.p95} ms. Throughput{' '}
              {start.throughput === doubled.throughput
                ? 'stays at ' + start.throughput
                : 'changes from ' + start.throughput + ' to ' + doubled.throughput}{' '}
              workflows/s.
            </p>
            <a href={example(initial.topology, doubled.n, initial.workers)}>
              Explore the {doubled.n}-agent forecast →
            </a>
          </div>
        </div>
        <div className="questions">
          {[
            [
              'Demand rises and requests slow down',
              'Compare completion rates and latency as more agents run together.',
            ],
            [
              'Which resource needs more capacity?',
              'Trace the steps that depend on inference, retrieval or a shared API.',
            ],
            [
              'More workers, same throughput',
              'Check whether a shared pool still limits how many requests can run at once.',
            ],
            [
              'Averages hide slow requests',
              'Switch from mean latency to P95 to see when roughly 95% of workflows finish.',
            ],
          ].map(([q, a]) => (
            <div key={q}>
              <h3>{q}</h3>
              <p>{a}</p>
            </div>
          ))}
        </div>
      </section>
      <section id="product">
        <div className="kicker">Product</div>
        <h2>Performance engineering for AI agents.</h2>
        <div className="pillars">
          {(
            [
              [
                ChartNoAxesCombined,
                'Forecast performance',
                'Available · Research scenarios',
                'See where throughput levels off and how shared resources affect latency as concurrency grows.',
                'Explore the playground',
                '#playground',
              ],
              [
                GitPullRequest,
                'Test performance regressions',
                'Planned · Seeking design partners',
                'Help define how teams could compare workflow revisions and flag latency regressions before release.',
                'Discuss a regression-testing pilot',
                '#design-partners',
              ],
              [
                Server,
                'Simulate infrastructure changes',
                'Available · Synthetic scenarios',
                'Compare worker counts in supported configurations. A digital twin of your infrastructure is a longer-term goal.',
                'Compare configurations',
                example('invoice-shared', 16, 4),
              ],
            ] as const
          ).map(([Icon, name, status, body, label, url]) => (
            <div key={name}>
              <Icon size={30} />
              <div className="status">{status}</div>
              <h3>{name}</h3>
              <p>{body}</p>
              <a href={url}>{label} →</a>
            </div>
          ))}
        </div>
      </section>
    </>
  )
}

export function Decisions() {
  return (
    <>
      <section id="how">
        <div className="kicker">How it works</div>
        <h2>From workflow to load test</h2>
        <div className="steps">
          {(
            [
              [
                Workflow,
                'Model the workflow',
                'Map dependencies and shared services. Inspect the timing and retry assumptions behind each step.',
              ],
              [
                SlidersHorizontal,
                'Explore configurations',
                'Change agent concurrency and worker counts in the bundled synthetic workflows. Compare forecasts side by side.',
              ],
              [
                ListChecks,
                'Evaluate before deployment',
                'Look for missing evidence. Choose configurations to validate under load on independent infrastructure.',
              ],
            ] as const
          ).map(([Icon, name, body], i) => (
            <div key={name}>
              <Icon />
              <h3>
                0{i + 1} / {name}
              </h3>
              <p>{body}</p>
            </div>
          ))}
        </div>
        <p>
          Run the <a href="#documentation">Python toolkit locally</a> for custom experiments. Modeling your
          own workload is an <a href="#design-partners">exploratory collaboration</a>.
        </p>
      </section>
      <section id="use-cases">
        <div className="kicker">Use cases</div>
        <h2>What are you trying to solve?</h2>
        {[
          [
            'Capacity planning',
            'What changes when 24 agents run at once?',
            'Try 24 agents',
            example(initial.topology, 24, 3),
          ],
          [
            'Infrastructure sizing',
            'Which retrieval worker counts should we evaluate?',
            'Size retrieval',
            example('support-retrieval', 12, 4),
          ],
          [
            'Bottleneck investigation',
            'Which tools compete for a shared resource?',
            'Inspect tool dependencies',
            example('engineering-tools', 16, 4, 'workflows'),
          ],
          [
            'Deployment readiness',
            'Which ERP loads deserve an independent test?',
            'Compare ERP loads',
            example('invoice-erp', 16, 2),
          ],
          [
            'Regression testing',
            'Could a new workflow change introduce latency regressions?',
            'Discuss testing',
            '#design-partners',
            'Planned',
          ],
          [
            'Infrastructure cost planning',
            'How might worker requirements affect operating expenses?',
            'Discuss costs',
            '#design-partners',
            'Exploratory',
          ],
        ].map(([title, body, label, url, status]) => (
          <div className="decision" key={title}>
            <h3>
              {title}
              {status && <b>{status}</b>}
            </h3>
            <p>{body}</p>
            <a href={url}>{label} →</a>
          </div>
        ))}
      </section>
    </>
  )
}

const destination = (import.meta.env.VITE_PUBLIC_CONTACT ?? '').trim()
declare const __LOCAL_DEMO__: boolean
const testOnly = __LOCAL_DEMO__ && !destination
const address = testOnly ? 'test-only@example.com' : destination
const draftBody = `What are you building?

What performance problem are you experiencing?

What is your approximate workload volume?

What would you like to investigate?

Please omit sensitive data, private traces, customer information and proprietary code.`

function Contact() {
  const [subject, setSubject] = useState('')
  const [copied, setCopied] = useState(false)
  const draft = 'AgentLoadLab — ' + subject
  return (
    <div id="contact">
      <p>
        Keep it high-level. Please omit sensitive data, private traces, customer information and proprietary
        source code.
      </p>
      <p>Choose a topic to prepare a draft.</p>
      <div className="actions">
        {['Discuss your workload', 'Become a design partner'].map((s) => (
          <button
            aria-pressed={subject === s}
            aria-controls="pilot-draft"
            key={s}
            onClick={() => {
              setSubject(s)
              setCopied(false)
            }}
          >
            {s} <ArrowRight />
          </button>
        ))}
      </div>
      <div id="pilot-draft" aria-live="polite">
        {subject && (
          <div className="draft">
            <h3>{draft}</h3>
            <p>Optional prompts for your message. Nothing is sent automatically.</p>
            {address ? (
              <>
                <a
                  className="primary"
                  href={`mailto:${address}?subject=${encodeURIComponent(draft)}&body=${encodeURIComponent(draftBody)}`}
                >
                  {testOnly ? 'Test only · Open example.com draft' : 'Open email draft'}
                </a>
                <details>
                  <summary>Preview prompts</summary>
                  <pre>{draftBody}</pre>
                </details>
              </>
            ) : (
              <>
                <p>
                  Pilot email is not configured. Copy the draft and check Om’s GitHub profile for public
                  contact options. GitHub issues are public.
                </p>
                <textarea
                  aria-label="Draft for manual copying"
                  readOnly
                  value={draft + '\n\n' + draftBody}
                  onFocus={(e) => e.target.select()}
                />
                <button
                  onClick={async () => {
                    try {
                      await navigator.clipboard.writeText(draft + '\n\n' + draftBody)
                      setCopied(true)
                    } catch {
                      document.querySelector<HTMLTextAreaElement>('#contact textarea')?.focus()
                    }
                  }}
                >
                  {copied ? 'Draft copied' : 'Copy draft'}
                </button>{' '}
                <a href={profile}>Om on GitHub ↗</a>
              </>
            )}
          </div>
        )}
      </div>
    </div>
  )
}

export function Partners() {
  return (
    <>
      <section id="design-partners">
        <div className="kicker">Design partners</div>
        <h2>What would happen if your AI workload doubled tomorrow?</h2>
        <div className="split">
          <div>
            <p>
              We’re looking for engineering teams building AI agents, retrieval systems and enterprise
              automation platforms to help evaluate AgentLoadLab against real-world workloads.
            </p>
            <ul>
              <li>Map your architecture, performance questions and deployment constraints.</li>
              <li>Explore modeling options and compare potential configurations.</li>
              <li>Identify opportunities for independent load testing.</li>
            </ul>
          </div>
          <div>
            <h3>An early-stage research and product collaboration</h3>
            <p>
              We agree on commercial pilot scope individually. Performance improvements aren’t guaranteed.
              Initial conversations require no production credentials.
            </p>
            <Contact />
          </div>
        </div>
      </section>
      <section id="about" className="split">
        <div>
          <div className="kicker">About the founder</div>
          <h2>Om Choudhary, PhD</h2>
          <p>Pittsburgh, Pennsylvania</p>
          <a href={profile}>
            <Github size={16} /> GitHub <ArrowUpRight size={14} />
          </a>
        </div>
        <div>
          <h3>Can we spot the limits of an agent workflow before deploying it at scale?</h3>
          <p>
            That question led Om to build AgentLoadLab. His background spans AI engineering, enterprise AI
            applications, distributed systems, GPU computing, performance engineering and scientific
            simulation.
          </p>
          <p>Om trained in research at Carnegie Mellon University and the University of Pittsburgh.</p>
        </div>
      </section>
    </>
  )
}

export function Resources() {
  return (
    <div className="links">
      <a href={method}>Mathematical model ↗</a>
      <a href={reproduce}>Reproduction instructions ↗</a>
      <a href={docs + 'docs/RESEARCH.md'}>All reports and JSON evidence ↗</a>
    </div>
  )
}

export function FooterLinks() {
  return (
    <div className="footerLinks">
      {Object.entries({
        Product: [
          ['Playground', '#playground'],
          ['Workflows', '#workflows'],
          ['Use cases', '#use-cases'],
          ['Demo', '#demo'],
        ],
        Research: [
          ['Published studies', '#research'],
          ['Methodology', method],
          ['Reproduction', reproduce],
        ],
        'Open source': [
          ['GitHub', repo],
          ['Documentation', docs + 'docs/INDEX.md'],
          ['Contributing', docs + 'CONTRIBUTING.md'],
          ['Issues', repo + '/issues'],
          ['License', docs + 'LICENSE'],
        ],
        Project: [
          ['About', '#about'],
          ['Design partners', '#design-partners'],
          ['Contact', '#contact'],
        ],
      }).map(([name, links]) => (
        <div key={name}>
          <strong>{name}</strong>
          {links.map(([label, url]) => (
            <a key={label} href={url}>
              {label}
            </a>
          ))}
        </div>
      ))}
    </div>
  )
}
