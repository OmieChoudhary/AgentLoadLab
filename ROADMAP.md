# Maintenance priorities

The forecasting engine, synthetic workload studies, experimental advisor and
dashboard are in the v0.1.0 candidate. See the
[historical implementation roadmap](docs/IMPLEMENTATION_ROADMAP.md) for
design context and the [research index](docs/RESEARCH.md) for the evidence.

- Verify installation on additional supported environments and improve
  setup diagnostics where users hit reproducible failures.
- Document trace conversions with examples that preserve dependency,
  branch and retry evidence.
- Improve evidence provenance and accessibility in the dashboard where
  existing data supports it.

These priorities are contribution candidates. The invoice operational
verdict remains NO-GO. Production autoscaling and safety certification
are outside the current scope.
