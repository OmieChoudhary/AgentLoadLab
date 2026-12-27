# Reproducible Enterprise Workloads

All data, names and identifiers are fictional. Each workflow has a deterministic
fixture mode and a seeded stochastic mode. Completion is checked by a separate
programmatic verifier over final synthetic state plus required trace invariants.

| Workload | Task graph and parallelism | Tools/services | Branches/retries | Completion and bottleneck candidates |
|---|---|---|---|---|
| Invoice exception investigation | `receive -> fetch_invoice/PO/receipt (parallel) -> ERP lookup -> classify -> propose -> verify` | ERP, database, document store, internal policy API, LLM, auth | Missing receipt vs price mismatch; transient ERP retry, max 2 with backoff | Correct exception class and proposal references all source docs; ERP, document store, LLM |
| Customer support resolution | `authenticate -> retrieve_customer -> retrieve_orders (parallel) -> policy lookup -> draft -> risk review -> send/queue` | CRM, database, internal API, LLM, auth | VIP/escalation/refund branches; CRM/API retries | Correct customer/order and policy-compliant disposition; CRM, policy API, LLM |
| Document extraction and synthesis | `ingest -> OCR/extract (parallel pages) -> schema validate -> enrich -> synthesize -> citation verify` | Document storage, internal API, database, LLM, auth | Low-confidence page reprocess; validation retry | Required fields and citations match fixture; document store, LLM, database |
| Repository analysis | `clone/index -> search (parallel) -> test/read evidence -> dependency graph -> summarize -> verify` | Internal API, database, document storage, LLM, auth | Large repo branch, test timeout retry, recursive delegation bounded by depth 2 | Findings cite files and tests; internal API, database, LLM |
| Multi-stage research | `plan -> parallel search/retrieve -> deduplicate -> critique -> synthesize -> fact-check` | Internal API, database, document storage, LLM, auth | Evidence gap causes extra search; provider rate-limit retry | Claims trace to fictional sources and verifier rubric; internal API, LLM, rate limiter |

## Synthetic services

| Service | State and controls | Candidate failure/limit |
|---|---|---|
| CRM | Customer/ticket records, bounded worker pool | Queue, stale version, transient timeout |
| ERP | Invoice/order/receipt records | Heavy-tailed lookup, retryable 5xx, rate limit |
| Database | Relational fixture, connection pool, query classes | Pool exhaustion, lock delay, query tail |
| Document storage | Objects and page metadata | Size-dependent service, cache hit/miss |
| Internal API | Policy/search/graph endpoints | Shared quota, correlated slow periods |
| Authentication | Token/session cache and finite workers | Burst login, token expiry, dependency failure |
| LLM inference | Seeded response fixture with input/output lengths | Finite workers, batching surrogate, token-dependent service time |

The HTTP validator exposes the same logical endpoints but is implemented
independently from simulation services. The simulator may model the services as
resources; neither implementation may call external systems.

## Workload parameters

Every generated instance records task class, branch decisions, parallel width,
delegation depth, input sizes, retry seed, arrival timestamp and expected
quality predicate. Candidate values are configured, not hard-coded: sequential
width 1, parallel width 2–8, retry probability 0–0.3, branch entropy low/high,
and service-time distributions deterministic, lognormal or Pareto-truncated.

## Verification

Each verifier returns `(passed, score, reasons)` and checks state, required
tool-call relationships, citations/references, no forbidden fictional data
leakage, latency-independent quality criteria and trace completeness. Quality
is never inferred from latency or model-token count.
