# Operational readiness

Load the `operational-readiness` skill before writing or changing service code
that handles requests, calls external systems, or emits telemetry.

- Read `docs/operational.md` (falling back to `.claude/operational.md` if
  absent) at the repository root for the project's metrics, logging,
  resilience, tracing, and feature-flag conventions.
- Cover metrics (OM), structured logging (OL), timeouts, retries, and
  fallbacks (OR), distributed tracing (OT), and feature gating (OF) as part
  of the change.
