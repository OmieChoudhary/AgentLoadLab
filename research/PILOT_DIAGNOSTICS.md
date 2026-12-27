# Milestone 5A pilot diagnostics

These are virtual simulator outputs, not measured fixture runs, prediction
accuracy, or safe-concurrency findings. They used unchanged pilot service means
(10 ms constant), one warm-up-free 5 s measurement interval, 1 s drain, zero
background, seed 41/42/43 and closed populations 1/10/20/32. Every case reached
the horizon. No retries, failures, timeouts or unfinished workflows occurred.
Offers include closed-loop starts through admission closure. Measurement
throughput counts successful completions on the inclusive end tick divided by
5 s. Drain completions are separate. Latency percentiles cover observed
post-warm-up admissions followed through drain. Percentiles use nearest rank.
Ranges are min–max across three seeds, not confidence intervals.

|Topology|Agents|Offered|Successful in measurement|Successful in drain|Throughput/s|P50 ms|P95 ms|P99 ms|Retry amplification|Max backend|Constraining service evidence at seed 41|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|ERP|1|100|100|0|20.0|50|50|50|1.0|3|None near saturation, utilization .20|
|ERP|10|505|496|9|99.2|100|100|100|1.0|19|erp .998 utilization, 5.01 mean queue, max 8|
|ERP|20|515|496|19|99.2|200|200|200|1.0|25–28|erp .998, 14.96 mean queue, max 17|
|ERP|32|527|496|31|99.2|320|320|320|1.0|30–32|erp .998, 26.87 mean queue, max 28; db .996, queue 0|
|Inference|1|100|100|0|20.0|50|50|50|1.0|3|None near saturation, utilization .20|
|Inference|10|505|496|9|99.2|100|100|100|1.0|26|llm .992 utilization, 4.97–4.98 mean queue, max 8|
|Inference|20|515|496|19|99.2|200|200|200|1.0|38–42|llm .992, 14.84–14.85 mean queue, max 16–17|
|Inference|32|527|496|31|99.2|320|320|320|1.0|48|llm .992, 26.61–26.64 mean queue, max 27|
|Shared API|1|100|100|0|20.0|50|50|50|1.0|3|api .29–.318 utilization|
|Shared API|10|330–338|321–328|9–10|64.2–65.6|150–170|200|200|1.0|26|api .996 utilization, 6.66–6.74 mean queue, max 9|
|Shared API|20|340–347|321–327|19–20|64.2–65.4|250–340|400|400–410|1.0|37|api .996, 16.59–16.66 mean queue, max 19|
|Shared API|32|352–356|320–325|31–32|64.0–65.0|360–480|640|640–650|1.0|41|api .996, 28.48–28.54 mean queue, max 31|

ERP and inference match exactly because their modeled route visits and means are
the same. In ERP, ERP and DB each have one worker and a 10 ms deterministic
service time. Every invoice visits both in sequence, so each is bounded near
100 requests/s; the ERP queue accumulates first and DB remains busy without a
queue. In inference, ERP and DB each have eight workers and the LLM has one.
Each workflow visits one ERP, DB and LLM operation, so the LLM bounds capacity
near 100/s. In both cases the 64 global request slots are not limiting: mean
active workflow count equals configured concurrency, and doubling slots changes
neither throughput nor latency. The shared API has one worker and is visited by
all workflows, with an extra API call on the missing-receipt branch. Its offered
visit ratio gives about 64–66 successful workflows/s. Queue depth and tail
latency rise with concurrency while throughput remains flat in these windows.
This is saturation-like simulator behavior, not evidence of empirical
sustainable operating points.

One-factor perturbations used seed 41 at concurrency 32. Doubling ERP workers
raised utilization only by moving the deep queue to the one-worker DB. Doubling
DB workers left ERP unchanged. Doubling global request slots did not change ERP
throughput (99.2/s). Doubling LLM workers raised inference throughput from
99.2/s to 198.4/s and reduced p95 from 320 to 160 ms; the API became busier but
not limiting. Doubling API workers raised shared-topology throughput from
64.2/s to 131.2/s and reduced p95 from 640 to 320 ms. These controlled
counterfactuals support causal claims only about this declared simulator model.

There is no implementation defect indicated by the identical ERP/inference
counts. Worker settings are active and diagnostics show different queues at the
configured limiting services. The short window bounds completed counts and
makes equal throughput likely once either 100/s limit is reached. Original
worker allocations differ but aggregate modeled demand and effective capacities
coincide. The shared API's branch-dependent visit ratio and deterministic
admission ordinals give seed variation. No empirical fixture test was run.
