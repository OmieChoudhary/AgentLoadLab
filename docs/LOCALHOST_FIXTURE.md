# Local invoice measurement

The default safety cap is ten logical agents. For explicitly bounded
closed-loop controls, `fixture run --extended-closed-loop` permits up to
32 subject to the configuration's lower limit. The mode leaves backend
worker counts and request slots unchanged. See the
[operational follow-up draft](../research/OPERATIONAL_FOLLOWUP.md).

From the repository root:

```sh
uv sync
run=$(uv run agentloadlab fixture smoke configs/invoice-erp.json --seed 41 --concurrency 2)
uv run agentloadlab fixture inspect "$run"
uv run agentloadlab fixture run configs/invoice-shared.json --duration 1 --arrival-rate 8 --concurrency 2
```

One event loop runs an HTTP/1.0 origin on an ephemeral IPv4 loopback port plus a bounded stream client. Routes require a per-run random path token. Each attempt opens a fresh local connection. The client has a fixed socket destination and uses neither proxy discovery nor redirect handling. Services emulate elapsed work with asynchronous sleeps. Documents report receipt presence, ERP and database return synthetic amounts, and the inference stub returns a proposed exception class. The verifier checks source identifiers, amount discrepancy and the receipt-based classification. This measures fixture correctness only.

Closed agents repeat the configured graph until admissions close. Open arrivals follow a fixed schedule and count drops at the logical admission cap. Independent nodes run concurrently and wait for their declared predecessors. Missing receipts trigger an extra internal API call. Each topology specifies worker counts. Optional service fields include a finite queue limit (default global request cap), minimum spacing via rate_limit_per_s, failure_probability, latency_distribution (constant or exponential with mean service_time_ms), and shared_pool for routes with a common worker semaphore. Waiting limits apply per route. All sample services see zero extraneous background traffic.

Admission and occupancy updates happen before yielding. A client task timeout includes waiting for the global request slot. Timed-out calls can continue occupying workers and overlap a retry. The client drains logical work for up to one second and cancels unfinished workflows. At shutdown the server explicitly cancels outstanding work and releases permits. Every recorded private visit has an outcome. Queue wait is start minus admission and execution time is end minus start. Rejected visits have no start.

The manifest indexes three versioned JSON artifacts. observations.json carries client attempts and workflow outcomes. diagnostics.json contains the effective configuration, stochastic input address example, server timestamps, queue/worker snapshots and per-route busy fractions integrated over the measurement window. For a shared pool sum its routes' fractions. summary.json reports cold-start throughput over the admission window (zero warm-up), and latency/outcome statistics for the offered cohort through drain. Quantiles use nearest rank at 50/95/99 percent. Empty samples return null. Incomplete workflows have observed end/cancellation timestamps and separate counts and are excluded from completed-latency quantiles. Attempt latency includes outcomes observed at the client deadline. Small samples can produce identical tail quantiles.

Inspect generator wait, open-arrival lag, event-loop lag and dropped arrivals before interpreting throughput. Scheduling, fresh TCP connections, clock granularity and sharing the driver CPU can affect all observations. Seeded case choices, latencies and failures use logical identifiers. Timing, UUIDs, and the number of admitted cases vary. A single short run provides no sustained capacity estimate.

Support RAG and Software Engineering configurations emit the optional
`client_dag_v1` public trace extension. Each client node opportunity records
its active logical predecessors and an explicit boolean when conditional.
False records a skipped node. Without an opportunity record, the observer
does not infer a skipped decision. Attempts carry their logical operation
and all direct successful predecessor request IDs. The workflow instance
and logical operation identify a retry family, and the attempt number
identifies a member. Local nodes are represented by their ready events and
logical edges. The existing sparse invoice records remain readable.
No backend scheduling, queue state, service demand or capacity enters
the public extension.

In the new configurations `selected` operations share one synthetic
client route flag within a workflow. Simulation and fixture execution
derive their choices independently. The estimators can observe decisions
at reached nodes. The controlled graph names the shared rule, permitting
B4 to estimate one probability from observed workflow-level flags.
