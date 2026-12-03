# Kiro Aftermath — verified implementation work (v1.0)

This file records **implemented and tested** capabilities in the repository, not a promised schedule. `[x]` reflects code or an automated regression check that is present; a checkmark does **not** imply production certification or a real Kiro runtime integration.

- [x] Stable preparation identity, immutable request digest, SQLite uniqueness and concurrency tests (`kiro_aftermath/app.py`, `db.py`).
- [x] Durable decision + send-uncertainty barrier before mock external dispatch (`tests/test_reference.py`).
- [x] Separate mock receiver with and without enforced idempotency; independent simulator observation.
- [x] Property/falsifiability tests of `safe_retry` and `classify_impact`.
- [x] `UNKNOWN` preserved after lost acknowledgement; conflicting evidence cannot grant a retry.
- [x] Local case certificate, HMAC demo handoff, external checkpoint and impact API.
- [x] Canonical MCP registrations in `kiro_aftermath/mcp_bridge.py` (SDK bridge, actual Kiro handshake unverified).
- [x] Guided Ghost Operation laboratory, safe mock comparison and human-readable decision explanations.
- [x] Kiro hook definitions with executable regression commands and automated tests of their configuration.
- [ ] Certified AWS/Stripe provider adapters, production egress isolation, IAM and vendor attestations (**not implemented**).
- [ ] End-to-end handshake and tool invocation against a live Kiro installation (**not verified here**).

Related: [requirements](requirements.md), [design](design.md), [source README](../../../README.md).

### v0.7 release gates
- [x] Independent initial-send claim and paired lineage (loss and old snapshot regressions).
- [x] Stable correlation, digest validation, acquisition order and explicit initial blocking.
- [x] Demo owner checks, handoff envelope validation, event linkage and late-state guard.
- [x] Single English executable architecture; research model not part of competition runtime.
- [ ] Entrant runs actual Kiro acceptance and records real use, hook execution and development changes.
- [ ] Publish accessible GitHub/test-build URLs and a public English demo video before cutoff.

### v1.0 release gates
- [x] Distinguish current validity from historical effect and transport; detect tested unilateral receiver rollback and identity mismatches.
- [x] Recover exact orphaned witness as uncertain; unsafe retry remains blocked.
- [x] Bind executable contracts, type HTTP responses, expose full MCP inspection/recovery, owner-scoped inbox and separate signing key.
- [x] Historical 1.0 fixed-scenario web experiment (removed in 1.2) and read-only Crew companion.
- [ ] Run actual Kiro and Crew host acceptance; publish real evidence and public test build. Do not mark complete until verified.

### v1.0.1 audit gates
- [x] Bounded health probe and explicit scope; per-operation fail-closed regression.
- [x] Public identity derivation compatibility; conflict priority regression.
- [x] New-schema cleanup, fixed-length HTTP diagnostics, MCP header/response validation and single-use SQLite ownership documentation.
- [ ] Live Kiro/Crew host acceptance remains an entrant task.

### v1.0.2 independent re-audit gates
- [x] Partial evidence loss, witness integrity, binding corruption, strict JSON and inbox regressions (28 Python cases).
- [x] Chromium stale preview, stale recovery/receipt, transport history and gateway error regressions.
- [x] Crew deferred review controller regression tests and dist rebuild.
- [x] Original v1.0.1 data pair reopened with stable identifiers and valid evidence.
- [ ] Real Kiro/Crew host and MCP handshake; public test build and entrant evidence remain unverified.

### v1.0.3 adversarial-audit gates
- [x] Operational witness, binding cardinality, revision membership, storage, handoff, late transport, attempt order and recovery-plan regressions.
- [x] Chromium snapshot-null preview, plan and receipt interleavings.
- [x] Legacy v100 source-created stores verified without destructive migration.
- [ ] Live Kiro/Crew host, SDK handshake and public test build remain unverified.

### 1.1 RC verification gates
- [x] All eight inspection-validity orders, 720 admission combinations, eight targeted policy mutants.
- [x] Receiver types and claim integrity; aggregate ownership and membership; metadata and signing; strict Crew import.
- [x] Six independent abrupt process exits and receiver write-lock test.
- [x] Baseline and new Python/Node tests; socket HTTP API, DOM bridge, wheel and legacy pair checks.
- [ ] Full-product coverage/mutation campaign, actual browser navigation (blocked in authoring environment), SDK MCP, live Kiro/Crew and public test build.

### Native edition 1.2 RC1
- [x] Remove standalone public web simulator and deployment entry points.
- [x] Native Crew app backend with signed owner-scoped GET routes, same local gateway, and SDK reviewer draft.
- [x] Preserve offline handoff inspection and original engine.
- [ ] Verify updated Crew 1.1.1 inside actual host. Prior RC1 IDE/MCP and Crew 1.0.2 results are documented in the development log.
