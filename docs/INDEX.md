# AgentLoadLab documentation

| Topic | Start here |
| --- | --- |
| First launch | [README](../README.md), [Dashboard](DASHBOARD.md), [Static playground](PUBLIC_WEBSITE.md) |
| Commands and examples | [Prediction CLI](PREDICTION_CLI.md), [Executable examples](../examples/) |
| Workloads | [Shared-resource contention](SHARED_RESOURCE_CONTENTION.md), [Configuration guide](WORKLOAD_CONFIGURATION.md), [Specifications](WORKLOAD_SPECIFICATIONS.md), [Schemas](DATA_SCHEMAS.md), [Bundled configurations](../configs/) |
| Forecasting | [Analytical methods](ANALYTICAL_ESTIMATORS.md), [Replay](TRACE_REPLAY.md), [Stochastic prediction](STOCHASTIC_PREDICTION.md), [Prediction contracts](PREDICTION_CONTRACTS.md) |
| Evidence and uncertainty | [Calibration datasets](CALIBRATION_DATASETS.md), [Evidence qualification](EVIDENCE_AND_DECISION_QUALIFICATION.md), [Observability](OBSERVABILITY_AND_IDENTIFIABILITY.md), [Bootstrap sensitivity](UNCERTAINTY.md), [Structural scenarios](STRUCTURAL_UNCERTAINTY.md) |
| Scaling advice | [Scaling Advisor](SCALING_ADVISOR.md), [Controller design](SCALING_CONTROLLER.md) |
| Methodology and results | [Research overview](RESEARCH.md), [Release provenance](RESEARCH_PROVENANCE.md), [Independent validation](VALIDATION_INDEPENDENCE.md), [Localhost fixture](LOCALHOST_FIXTURE.md) |
| Development | [System architecture](ARCHITECTURE.md), [Simulation kernel](SIMULATION_KERNEL.md), [Contributing](../CONTRIBUTING.md), [Attribution](THIRD_PARTY_NOTICES.md) |

## Data and execution paths

```mermaid
flowchart LR
    T["Observable workflow evidence"] --> C["Validated calibration"]
    C --> P["Select predictor"]
    D["Declared infrastructure"] --> P
    P --> R["Replay, simulation, or analytical method"]
    R --> E["Evidence qualification"]
    E --> A["Experimental advisory decision"]
    E --> U["CLI and dashboard"]
    A --> U
    R --> S["Independent assessment"]
    F["Localhost measurements"] --> S
    S --> H["Frozen study summaries"]
    H --> U
```

During formal assessments, held-out fixture outcomes stay outside predictor
inputs. The dashboard displays compact frozen summaries and runs live
forecasts against bundled synthetic calibration.
