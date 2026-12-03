# Kiro Aftermath — Recoverable External Actions

These are product requirements, not evidence that the integrations are implemented.

## R-01 Stable preparation
WHEN an agent prepares an external effect with a given demo tenant, principal and business operation ID, THE SYSTEM SHALL return the same operation and binding for equivalent canonical parameters.

## R-02 Conflicting parameters
WHEN the same logical business operation ID is reused with materially different canonical parameters, THE SYSTEM SHALL reject the request with a typed conflict and SHALL NOT create a second external binding.

## R-03 Unknown after timeout
WHEN a protected call may have been sent but its response is lost, THE SYSTEM SHALL retain effect knowledge as UNKNOWN until valid external evidence supports a stronger claim.

## R-04 Remote idempotency
WHEN the receiver's scoped deduplication guarantee, identical parameters and retention window are proved, THE SYSTEM SHALL permit SAME_KEY retry unless another safety condition forbids it.

## R-05 Fresh key
WHEN there is no sound proof of effect absence and in-flight closure, THE SYSTEM SHALL block a FRESH_KEY retry that could duplicate the effect.

## R-06 Evidence boundaries
WHEN an external effect is inferred only from a mock or unsigned source, THE SYSTEM SHALL indicate that provenance and SHALL NOT label it an independently attested vendor result.

## R-07 Non-mutating assessment
WHEN an agent calls an evaluate tool, THE SYSTEM SHALL NOT dispatch an external operation, regardless of request content.

## R-08 Public integration
WHEN installed as a Kiro Power, THE SYSTEM SHOULD expose documented MCP tools; the optional reference MCP bridge supports only the tool subset recorded in README.

## R-09 Database isolation
WHEN tenant data is accessed in production, THE SYSTEM SHALL derive tenant identity from verified authentication and enforce tenant segregation in database roles and policies; test-only headers SHALL NOT be treated as verified identity.

## R-10 Continuity
WHEN the ledger and receiver do not share an established epoch, THE SYSTEM SHALL refuse dispatch and SHALL NOT silently pair a replacement with an existing store.

## R-11 Prior send witness
WHEN an independent claim or matching effect exists but no local attempt is present, THE SYSTEM SHALL NOT admit a new initial send.

## R-12 Evidence identity and order
WHEN an observation contains a mismatched request digest, THE SYSTEM SHALL treat it as conflict. Observations SHALL be ordered by receiver acquisition revision, not ledger arrival order.

## R-13 Read-only inspection
WHEN an operator resumes an existing operation from its UUID, THE SYSTEM SHALL NOT dispatch a mutation.

## Final release additions
- Separate historical knowledge, transport status and current evidence validity in API, recovery, receipts and UI.
- Detect known unilateral receiver history loss and incompatible effect identities/revisions; block unsafe admission or continuation.
- Recover exact orphaned witnesses as uncertain; never infer no send.
- Pin executable receiver contracts. Provide operation inbox, structured MCP results and read-only handoff inspection.
- Isolate public fixed-scenario experiments from the local development gateway; no real provider credentials or arbitrary actions.

## v1.0.1 audit requirements
- Health probes SHALL be bounded, read-only and explicitly scoped to pair identity, not operation evidence.
- Public identity derivation SHALL preserve historical bindings and SHALL NOT imply authentication.
- When current evidence is contradictory, admission SHALL expose conflict ahead of a concurrent transport barrier.
- New schemas SHALL omit unused graph tables and redundant uniqueness. MCP SHALL refuse invalid header configuration before sending, and SHALL report malformed gateway responses as uncertain.

## v1.0.2 independent re-audit requirements
- Reject dispatch under partial loss or corruption of observation/event evidence and invalid binding or contract. Preserve surviving records.
- Strict JSON decoding before model validation; no duplicate members or invalid Unicode.
- Invalidate derived UI snapshots on state changes or inspection errors. Isolate damaged inbox entries; health is still lineage-only.
- Prevent stale Crew review completion from superseding current input.

## v1.0.3 adversarial-audit requirements

- Reject admission under detectable partial loss of operational witnesses or ambiguous binding; preserve records and isolate damage.
- Require membership of all referenced receiver acquisition revisions. No missing runtime store may be silently recreated by inspection.
- Keep current transport order independent of wall-clock changes, and record late outcomes without overwriting recovered attempts.
- Reject corrupt persisted handoffs and inconsistent metadata. Any invalidation discovered while calculating a plan or inspecting the UI must dominate older positive snapshots.

## 1.1 RC cross-cutting requirements

- Every response-level inspection participates in conservative reduction; plan decisions share a frozen context. No invalid-to-valid upgrade within one response.
- Receiver fields and claims must be valid and scope-consistent. Ownership is rechecked on aggregate reads; original membership must be verifiable before a positive completeness summary.
- Legacy missing witnesses remain explicitly unverified, never backfilled. Validate persisted timestamp syntax, checkpoint shapes and signing material. Document error states and strict offline JSON import.

## Native integration acceptance (1.2 RC1)

- The Crew app SHALL use the supported host App SDK and a host-managed local read-only backend, never a cloned Kiro interface.
- It SHALL display operations from the same gateway as Kiro IDE and distinguish a current read from historical evidence.
- It SHALL reject unauthenticated and non-owner proxy requests, restrict routes to fixed GETs, and transfer no dispatch authority.
- It SHALL open a reviewer draft with explicit `autoSend: false`; no automatic agent turn.
- The downloadable test build SHALL work locally without a hosted web simulator. Actual host acceptance remains required.
