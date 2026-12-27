# Research provenance

AgentLoadLab v0.1.0 was prepared from the verified archival development
snapshot `17e26c9`. This release repository starts with a new Git
history. Revisions cited in protocols, freeze receipts and reports
identify the archival history and may not resolve in a checkout of
this repository. The historical study identities and frozen protocol
digests are unchanged.

| Study | Distributed report | Compact results | Freeze receipt |
| --- | --- | --- | --- |
| Invoice pilot | [Report](../research/PILOT_RESULTS.md) | [JSON](../research/pilot_results.json) | [JSON](../research/pilot_freeze.json) |
| Invoice operational follow-up | [Report](../research/OPERATIONAL_FOLLOWUP_RESULTS.md) | [JSON](../research/operational_followup_results.json) | [JSON](../research/operational_followup_freeze.json) |
| Workflow generalization | [Report](../research/GENERALIZATION_RESULTS.md) | [JSON](../research/generalization_results.json) | [JSON](../research/generalization_freeze.json) |
| Controller evaluation | [Report](../research/CONTROLLER_EVALUATION_RESULTS.md) | [JSON](../research/controller_evaluation_results.json) | [JSON](../research/controller_evaluation_freeze.json) |

The checkout supports inspecting the protocol and freeze records,
comparing published numbers with the compact tables, and regenerating
dashboard summaries and examples. The bundled dashboard and prediction
quick start use separate synthetic demonstration inputs.

Offline rescoring of a formal study requires its original retained
prediction artifacts and independent measurements. Those raw run
directories are outside this distribution. Re-execution of a frozen
protocol can also require its archival implementation revision. See the
individual reports for commands and prerequisites.

The invoice operational verdict remains **NO-GO**. Lower throughput
error in the tested conditions did not establish safe concurrency
recommendations. The localhost experiments and experimental advisor
do not establish production reliability.
