"""Phase 2B reference probes: deterministic, opt-in, sandboxed.

Probes actively test observable behavior in a mock/authorized test
environment and produce WITNESS EVENTS, not verdicts. Every result is an
observation in the configured test environment, never a general safety
verdict. Probes are opt-in (default: none run), bounded (fixed case
sets), rate-limited, and fail-visible.
"""
