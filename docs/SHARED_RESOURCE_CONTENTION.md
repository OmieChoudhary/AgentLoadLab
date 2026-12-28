# Why a second agent can end up waiting

A logical agent can submit work. A service worker can run one operation at
a time. If one agent already keeps a worker busy, a second agent can add
to the queue without increasing throughput.

## Follow two requests

Agents A and B each submit one operation at time zero. Each workflow ends
when its operation finishes. Service takes exactly 10 ms, with no extra
overhead. The queue is first in, first out, with A winning the tie.

| Workers | 0–10 ms | 10–20 ms | A finishes | B finishes | Mean response |
| --- | --- | --- | ---: | ---: | ---: |
| One shared | A runs, B waits | B runs | 10 ms | 20 ms | 15 ms |
| Two independent | A and B run | Both done | 10 ms | 10 ms | 10 ms |

Response time is waiting time plus service time. With one worker, B waits
10 ms and runs for 10 ms. The mean is (10 + 20) / 2 = 15 ms. With two
workers, neither request waits, so the mean is (10 + 10) / 2 = 10 ms.

Both schedules use 2 × 10 = 20 worker-ms of service. The second schedule
finishes earlier because the two service intervals overlap.

## Estimate capacity

Under continuous demand, each worker completes one operation every 0.010 s.
One worker can therefore serve 1 / 0.010 = 100 operations/s. Two independent
workers can serve 2 / 0.010 = 200 operations/s. These ideal rates assume
the workers stay busy. Measuring sustained throughput requires a longer run
that accounts for overhead, dependencies and other bottlenecks.

## Try the bundled invoice scenario

1. In the [dashboard](DASHBOARD.md#try-the-bundled-scenarios), select
   **Invoice processing** and **Inference bottleneck**.
2. In **Scale Playground**, select **Llm** and change **Service workers**
   from 1 to 3.
3. Run the forecast and compare the two results at eight agents.

The bundled B3 scenario forecasts a rise from 96 to 155 workflows/s and a
drop in P95 response time from 80 to 50 ms. Tripling the inference workers
leaves other stages unchanged. These figures come from the synthetic
scenario and describe a forecast. The two-request table above is a
separate calculation.
