# Licensing and attribution

Project-owned AgentLoadLab source code is licensed under
[Apache License 2.0](../LICENSE). See the project [NOTICE](../NOTICE).
Bundled third-party components retain their upstream terms.

The checked-in dashboard bundles React and React DOM (MIT), Recharts
(MIT), Lucide (ISC with Feather attribution), and transitive modules.
The [bundled notices](../src/agentloadlab/dashboard_data/THIRD_PARTY_LICENSES.txt)
include the applicable upstream texts, including the Vite notice for the
generated browser helper. The wheel and source archive carry the same
notices. Python installs Pydantic and its dependency distributions
separately. The locked runtime distributions declare MIT for Pydantic,
Pydantic Core, annotated-types and typing-inspection, and PSF-2.0 for
typing-extensions. Their metadata and upstream notices travel with them.
Development dependencies are installed separately from the application.

The geometric mark and screenshots are project assets rendered with the
bundled dashboard. Workflow examples use fictional data. The dashboard
uses system fonts and loads no remote assets. The compact reports contain
results from the synthetic studies and exclude raw trace logs.

Regenerate the notices after frontend dependency or bundling changes with
`npm ci --prefix frontend` followed by
`node frontend/scripts/build-notices.mjs`. This builds temporary source
maps to identify bundled packages and retains their installed notice
texts. Keep those maps out of the distribution.
