## 1.2 RC1 — judge build revision 2

- Add documented Power activation instructions and portable local setup; optional no-LLM shared-gateway sample.
- Evidence Desk 1.1.1: searchable full operation IDs and bounded principal replay protection.
- Recovery engine and bundled wheel unchanged; real host acceptance still pending.

# Changelog

## 1.2.0rc1 — Native Kiro edition

- Retire the separate public web showcase and its deployment files. The local diagnostic remains.
- Crew 1.1.0 adds host-managed signed owner GET adapter to the same gateway, native operation inspection and a reviewer draft through the App SDK.
- Preserve MCP 1.x dependency pin verified by the entrant. No change to recovery policy or storage schema.
- Document historical actual Kiro use and new host acceptance pending.

## 1.1.0rc1 — Coherent decision context (release candidate)

- Replace independently interpreted plan decisions with one immutable, conservative `DecisionContext`; an invalid inspection dominates regardless of arrival order. Reconciliation includes its observation in the reduction.
- Validate receiver effect field types, exact and unambiguous claims, and receiver epoch before using witnesses or returning a simulated effect.
- Validate case/checkpoint member ownership and shape; add versioned aggregate witnesses without backfilling legacy data. Missing original membership prevents a positive completeness summary.
- Validate operational timestamp syntax and persisted text fields, isolate unreadable inbox metadata, and prevent regeneration of missing signing material in existing ledgers.
- Declare actual HTTP errors in OpenAPI. Crew 1.0.2 strictly parses duplicate keys, numeric lexemes and Unicode before digest checks.
- Add 49 Python regressions, seven Node tests, a targeted policy mutation campaign and socket HTTP smoke. Real host acceptance and public deployment remain pending.
- Scope remains a local simulator. See `docs/RELEASE_1.1_RC1.md` and `docs/verification_report.json`.

## 1.0.3 — Operational integrity and snapshot maintenance

- Validate preparation, attempt, decision, observation and transport witnesses before admission. New dispatch events include a versioned decision ID and ordinal; legacy v100 records are checked without fabricating historical IDs.
- Reject ambiguous bindings; new stores enforce one non-null external binding per operation. No destructive migration.
- Receiver observation revisions must still exist. Missing running stores are not recreated by service reads; unavailable storage has a typed error.
- Unify conditional transport finalization; late conflicts retain recovered barriers. Use witness ordinals rather than clocks for new attempt ordering.
- Fail closed on inconsistent recovery-plan reads, stale browser previews and derived cards, or corrupt persisted handoff JSON/digests.
- See `docs/AUDIT_1.0.3.md` and the current verification report. No new external-provider or host-integration guarantees.

## 1.0.2 — Independent re-audit maintenance release

- Validate observation/event witness correspondence in both directions, including exact decoded content, digest, observation identity, duplicated metadata and derived outcome. Partial loss or corruption fails closed; no automatic repair.
- Reject malformed persisted bindings with controlled 409 errors; isolate damaged operations in the owner-scoped inbox without scanning or changing health semantics.
- Strict raw JSON boundary: duplicate keys, non-finite numbers, invalid UTF-8/surrogates and excessive nesting are rejected before writes. Canonical identifiers are unchanged.
- Invalidate stale preview, recovery plan and receipt on evidence change or failed inspection; retain typed server denial and distinguish latest transport from historical timeouts.
- Crew review controller ignores results and errors for superseded input; bundle rebuilt. Six independent Node tests pass; real Crew host remains unverified.
- 171 Python tests pass (28 added), Chromium regressions pass, wheel and v1.0.1 store compatibility verified. See `docs/AUDIT_1.0.2.md`.

## 1.0.1 — Audit maintenance release

- Bound `/healthz` to two read-only lineage lookups with short SQLite lock timeouts; no cross-tenant scan. Replace the misleading `dispatch_continuity_verified` field with `paired_lineage_matches`, `scope` and `operation_evidence_checked`. Full per-operation evidence verification remains in admission and inspection.
- Name public identifier derivation explicitly; preserve the v1.0 binding and correlation algorithm and distinguish it from secret-key document authentication.
- Prioritize known conflicting evidence over concurrent dispatch in admission diagnostics (continuity failure still takes precedence).
- Remove redundant prepared-identity uniqueness and unused graph tables from new databases; existing v100 stores are left unchanged to preserve evidence.
- Reject chunked requests with an explanatory error. Validate MCP header configuration before network requests and handle malformed response shapes without suggesting a retry. Document single-owner connection lifetime.
- Add 16 regression checks for the independent audit report; update API schema, UI labels, package and release documentation.

## 1.0.0 — Kiroween release candidate

- Separate transport status, historical effect knowledge and current evidence validity. Detect incompatible same-revision observations, receiver rollback evidence, identity/digest mismatches and evidence tampering; refuse continuation on invalid evidence.
- Recover exact orphaned dispatch claims without asserting absence or automatically sending. Retain independently persisted send witness and stable correlation. Keep unsafe retries blocked.
- Bind versioned executable simulator contracts to operations; typed API responses and error distinction; 19 MCP tools including complete read-only inspection and explicit barrier recovery.
- Add operation inbox, live validity/transport indicators, correct Ghost classification, context recovery and handoff export. Persist dispatch denials. Explicit database schema boundary, closed connections, limited payloads and safe JSON integers, persistent separate signing key.
- Add isolated public showcase, Docker deployment, optional read-only Crew companion, revised acceptance and submission materials. Remove duplicated Power, unused historical SQL and non-executable schema proposals from the release. Preserve earlier ZIPs independently.
- Remaining boundaries: local mock providers only; no production identity, coordinated-rollback detector, actual Kiro/Crew host verification or public deployment in this build environment.
