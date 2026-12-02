# Executable architecture

One gateway and recovery engine, two principal interfaces (Kiro MCP/Power and Ghost Operations Console). The public showcase calls the same gateway in isolated temporary stores; the optional Crew companion reads exported documents offline.

```mermaid
flowchart TD
  K[Kiro MCP] --> A[FastAPI gateway]
  U[Ghost Operations Console] --> A
  S[Public fixed-scenario showcase] --> A
  A --> C[Identity and executable contract]
  A --> R[Admission kernel]
  R --> L[SQLite ledger]
  R --> W[Independent receiver witness]
  W --> D[Durable local send barrier]
  D --> P[Mock receiver]
  P --> E[Evidence validator]
  E --> L
  L --> H[Recovery plan and historical handoff]
  H --> O[Optional Crew Evidence Desk]
```

`app.py` orchestrates transactions and API calls. `core.py` defines restricted canonical JSON and retry predicates; `contracts.py` pins two built-in contracts; `providers.py` owns the independent mock receiver; `evidence.py` validates exact identity and projects history; `db.py` defines v100 storage; `impact.py` classifies caller-supplied dependency graphs; `responses.py` defines HTTP contracts; `mcp_bridge.py` maps tools to HTTP; `showcase.py` runs fixed ephemeral experiments. The UI is plain JavaScript with no external assets.

Initial dispatch acquires a receiver witness, persists a local admitted decision and `MAY_HAVE_BEEN_SENT` in a transaction, commits, then contacts the receiver. A failure between witness and local commit may strand the witness. Explicit recovery reconstructs an uncertain attempt only when its exact witness and continuity can be checked; it does not prove no send. The admission decision is evaluated again at dispatch. A late worker cannot overwrite a reclassified send barrier. Observations use receiver revision and exact effect sets, not arrival timestamps. Reads of knowledge distinguish historical evidence from the current local validity check; plans and receipts cannot treat known-invalid history as current proof.

The epoch is a shared logical namespace, not independent proof of continuity. Receiver witness, known revisions, current effect identities and ledger evidence checks detect tested unilateral loss/rollback cases. Coordinated rollback or privileged rewriting of both stores may be undetectable. This is a conservative simulator reference, not a distributed transaction protocol. See [safety model](SAFETY_MODEL.md).

The v1.0.1 health probe checks the two current lineage rows against the running gateway namespace; it does not inspect operation evidence, scan tenants or create missing databases. In v1.0.2 the operation-level checks additionally verify all event digests and the bidirectional observation/witness relationship before projection. Public deterministic binding/correlation identifiers preserve the v1.0 algorithm; their public namespace is not signing material. Impact graphs are transient caller-supplied inputs, not stored with cases. Existing v100 databases may retain obsolete graph tables and a redundant unique constraint; no destructive migration is performed. New databases omit both.

`json_boundary.py` provides strict decoding for inbound JSON and persisted evidence. `evidence.py` rejects missing or duplicate witnesses, inconsistent observation metadata and invalid event content before projecting knowledge. The inbox reads its latest attempt separately from the timeline and isolates a damaged binding as an unverified item. The console invalidates derived snapshots after changes or failed reads. No schema migration or evidence reconstruction is required.

### v1.0.3 operational integrity

Before knowledge projection, the runtime verifies the exact preparation witness, one binding, the attempt/start-event relationship, decisions and transport transitions, plus the observation/event relationship. New operational witnesses (version 2) include decision identifiers and monotonic per-operation attempt ordinals recorded in the same local transaction. Existing v100 stores retain their original schema and records; legacy decisions are validated as multisets and legacy attempt ordering uses existing SQLite insertion order, not a proof of chronology after arbitrary export/reimport. New stores enforce one non-null binding per operation. Referenced receiver acquisition revisions must still exist. Missing runtime databases are never recreated by inspection. A recovery plan that observes inconsistent or invalid evidence during its own calculation returns REVIEW-compatible guidance, not a stale continuation. The UI establishes a current inspection before a preview, plan or receipt after an invalidated snapshot; subsequent conflicting reads invalidate derived results. No response promises future freshness.

### 1.1 RC: shared decision policy

`decision.py` is the pure decision layer. `app.py` acquires local state and bounded receiver checks in a single request; plans retain three inspection probes and reduce them (plus any reconciliation observation) into a frozen `DecisionContext`. Both INITIAL and SAME_KEY policies are derived from that same context without further receiver I/O. Any failed inspection or disagreement in current knowledge/multiplicity dominates. A new request may establish new validity; this is not a distributed snapshot or a guarantee of future freshness. Dispatch acquires a new context under its existing transaction and receiver checks remain mandatory.

`aggregate_witnesses` is an additive v100 table; a new case or marker and its digest witness commit together. Existing stores are not backfilled. Owner checks and strict list decoding precede reads. A legacy or missing witness is explicitly unverified; positive case completeness requires an intact original membership witness. Do not downgrade.

Effect field validation is shared by receiver reads, dispatch and evidence projection. Operational metadata must be valid text and timestamps offset-aware, while event digest and witness order still have their original scope. Signing routes validate stored signing material rather than regenerate missing keys in an existing store.
