"""Martyslog Phase 2A — reference observer connector.

Records MCP traffic passing through the proxy as witness events, maintains a
local registry with first-seen baselines, and detects observable interface
drift (schema/toolset/version changes).

Honest limits (enforced in event schemas, verifier output, demo, report):
- records traffic THROUGH THIS PROXY only; bypass paths and other clients
  are out of view
- drift = observable interface difference; never a claim about intent,
  internal behavior, or "rug pull proven"
- baselines are first-seen/enrolled, never verified-good
- payload hashes are keyed digests; verification depends on key access
"""
