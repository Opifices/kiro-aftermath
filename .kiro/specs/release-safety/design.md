# Executable release design

The sole runtime specification is [Architecture](../../../docs/ARCHITECTURE.md). The Power and Lab share one FastAPI gateway, admission kernel and ledger. Independent receiver lineage and durable initial claims prevent silent re-admission in the tested loss/rollback scenarios. Stable business identity, digest-bound evidence and provider revisions are enforced in the local reference. No agent assertion may grant dispatch authority. Read-only recovery is allowed where the surviving receiver can be identified; uncertainty remains explicit. Production adapters and IAM are outside the current scope.

## Final release design delta
The runtime-owned `contracts.py` and `evidence.py` bind receiver capabilities and exact evidence to prepared identity. The projection preserves historical facts while `history_matches` checks known local continuity against the live simulator. Explicit claim recovery reconstructs an uncertain attempt, never deletes the independent witness. The old independent public showcase was retired in 1.2 RC1; Crew reads the local gateway through a signed GET-only backend or exported historical handoffs offline. See `docs/ARCHITECTURE.md` and `docs/SAFETY_MODEL.md` for current scope.

## v1.0.1 audit delta
Use a dedicated read-only lineage probe with two indexed reads. Keep per-operation validation in the existing gateway; no health result authorizes dispatch. Preserve deterministic identifier bytes while documenting their public namespace. Remove unused schema declarations for new stores without modifying existing v100 evidence. Validate MCP headers and JSON object responses.

## v1.0.2 independent re-audit delta
Strict raw JSON boundary and bidirectional event/observation verification precede projection. Binding validation emits a typed 409; inbox isolates operation integrity failures without full timeline deserialization. UI invalidates derived snapshots, and Crew review generation is captured before awaiting WebCrypto. Storage remains v100 and public identifiers are unchanged.

## v1.0.3 adversarial-audit design

Operational witness validation precedes knowledge projection. New version-2 event details link attempt ordinal and admission decision; legacy v100 decisions use multiset validation, with no rewritten history. New stores enforce single non-null bindings; existing stores are checked at runtime. Receiver revision membership is checked in its own snapshot. A shared conditional transport finalizer distinguishes normal and late outcomes. Recovery plans degrade on internally detected invalidation and UI preview/plan/receipt establish an inspection after snapshot loss. Health remains bounded and does not authorize actions.

## 1.1 RC design

Pure `DecisionContext.evaluate` consumes one immutable reduced request context. `reduce_inspections` rejects any invalid or disagreeing read. Recovery and reconciliation share it; dispatch rechecks independently. An additive aggregate witness table binds original membership and metadata at creation. Validations are common for receiver fields and scoped aggregate reads. Old v100 records remain inspectable without invented history.
