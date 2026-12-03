# Verification matrix — 1.1 RC1

| Invariant or family | Evidence in source | Residual limitation |
|---|---|---|
| INITIAL only with no earlier witness, SAME_KEY only with idempotent guarantee, FRESH_KEY never admitted | `decision.py`, `test_release_110.py::test_decision_context_exhaustive_policy`, prior gateway/property tests; targeted mutation script | Finite abstract state space, simulator contracts only |
| Any failed or disagreeing inspection dominates | `reduce_inspections`, all 8 validity patterns, transient receiver failure, prior late-invalidation and reconciliation tests | No future freshness/global cross-store snapshot |
| Preparation, binding and contract consistent | `prepare_readonly`, prior binding corruption and cardinality regressions | Coordinated rewrite not detectable |
| Attempt, decision, event and observation witness relationships | `evidence.py`, `test_audit_102.py`, `test_audit_103.py`, temporal/metadata variants | Not every field combination or DB page corruption covered |
| Receiver claim/revision and discoverable effect fields | `providers.py`, prior revision tests, BLOB/claim variants | No universal detection when all association fields are lost |
| Commit boundaries | Six separate process-exit tests and actual receiver write lock; prior concurrency and orphan tests | No full filesystem crash, rollback or distributed fencing certification |
| Case/checkpoint scope and original membership | Owner, malformed list, missing/deleted/substituted witness regressions | Legacy original membership not known; unkeyed local witness; independent per-operation reads |
| Signing material and handoffs | Prior HMAC tests and missing/malformed/changed key tests | No external key anchor or production IAM; explicit key override separate |
| Strict API and Crew parsing | Prior boundary tests, seven new Crew tests and API error contract | Crew offline does not verify HMAC; updated React host pending |
| Console snapshots | Previous browser regression suite retained; invalidation ordering fixed at backend | Browser socket navigation blocked; arbitrary UI races not exhaustive |
| API/installation | Generated OpenAPI, real loopback Uvicorn API test, wheel/legacy pairs | Actual MCP SDK handshake, Kiro/Crew host, Windows/Python 3.11 CI and public test-build unverified |
| Hackathon entry | Docs, Power, native Crew and secondary-prize drafts preserved | Entrant must verify rules, genuine Kiro use, eligibility, public links and submission |

No row implies universal proof. Whole-product coverage instrumentation timed out; isolated policy coverage and eight targeted mutations were measured. The current report distinguishes observed checks from future gates.

Native edition: `tests/test_native_crew.py` and `scripts/native_crew_smoke.py` test read-only projection and signed owner checks. Node tests check draft-only launch, expiry at click and stale selection. Actual host integration remains an acceptance gate.
