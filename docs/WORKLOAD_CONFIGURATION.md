# Configure a synthetic workload

Start with a [bundled configuration](../configs/) for invoice processing,
Customer Support RAG or Software Engineering. Save a copy with a distinct
configuration identity. Keep its workflow DAG, dependencies and resource
references consistent when changing services. Assign worker capacity,
holding demand, queue and rate limits, or shared pools in the supported
fields. Record the units and where every resource declaration came from.
[Schema reference](DATA_SCHEMAS.md) · [Workflow semantics](WORKFLOW_SIMULATION.md)

Validate and smoke-test a bundled example from the checkout.

```sh
uv run --offline agentloadlab validate configs/invoice-inference.json
uv run --offline agentloadlab inspect configs/invoice-inference.json
uv run --offline agentloadlab simulate smoke configs/invoice-inference.json
```

Use the same commands with your copied configuration. To forecast with
your own evidence, build supported calibration features and follow the
[prediction CLI](PREDICTION_CLI.md). The browser currently forecasts with
bundled workflows and calibration. Its artifact inspector accepts the
specific [AgentLoadLab formats](DASHBOARD.md#forecasting-and-evidence).
Arbitrary third-party traces require a deliberate adaptation to the
[calibration contract](CALIBRATION_DATASETS.md).
