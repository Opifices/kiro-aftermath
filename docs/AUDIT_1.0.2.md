# Independent re-audit closure — v1.0.2

This is the second, distinct independent audit (`Analisis_bugs_Kiro_Aftermath_v1.0.1(1).txt`), not the eight-point audit closed in v1.0.1. All storage damage tests use disposable SQLite files. No user database is repaired, rewritten or reset. This remains a simulator, not an external attestation or production-security claim.

## Findings and closure evidence

| ID | Change | Executed verification |
|---|---|---|
| BUG-01 | Observation/witness bijection, checked before projection; partial loss fails closed. | `test_damaged_evidence_fails_closed`, `test_partial_loss_and_handoff_scope`: all/partial observation deletion, combined receiver effect deletion, denied retry, no newly created effects. |
| BUG-02 | Invalidate previous preview on dispatch/error/changed snapshot; display typed denial and read-only refresh. | Chromium: actual API 409 after independent observation, retry disabled, current knowledge updated, actual 401, response loss after dispatch, failed refresh. |
| BUG-03 | Recovery plan and receipt cleared on snapshot change or failed inspection; receipt labels historical issue time and validity. | Chromium: receiver effect loss, stale continuation and positive receipt removed. API: damaged evidence prevents positive case certificate, recovery and handoff authority. |
| BUG-04 | Check duplicated observation metadata and derive outcome from validated evidence. | `test_damaged_evidence_fails_closed`: outcome/source/time/ID corruption. Equal-revision conflict fixture now has coherent IDs/digests in both copies; original precedence assertion unchanged. |
| BUG-05 | Strict UTF-8 JSON boundary, finite numbers, depth limit, safe validation errors. | `test_invalid_json_boundary`, `test_empty_and_valid_unicode`: NaN, infinities, unpaired surrogates, nested keys and lists, valid Unicode; no partial records. |
| BUG-06 | Validate persisted JSON object, canonical scope, binding and contract; controlled 409. | `test_binding_damage_isolated`: malformed/incorrect payload, noncanonical floats, duplicate keys, wrong binding digest and absent contract. |
| BUG-07 | Current transport from latest attempt; history stays in the timeline. | Chromium: timeout→ACK, ACK→timeout, active send barrier, transport error and normal response. |
| BUG-08 | Generation-owned asynchronous review controller wired to Crew editor; stale completion cannot publish. | Node tests: deferred old success and rejection after edit/new review; dist rebuilt. Full React component/real Crew host execution remains unverified. |
| BUG-09 | Reject duplicate JSON members before dictionary construction, including nested values. Browser sends literal payload to preserve server validation. | Raw API and Chromium tests; valid canonical identifiers unchanged. |
| BUG-10 | Recompute event digest from decoded details, require matching observation ID and exact digest, reject missing/extra witnesses. | Temporary database mutations: empty/invalid event JSON, wrong digest, deleted or duplicate witness; knowledge/receipt/dispatch fail closed. |
| BUG-11 | Owner-scoped inbox isolates operation-level binding/evidence damage; latest attempt query independent of timeline construction. | Healthy and damaged operations coexist in list; damaged timeline returns typed 409; healthy operation remains inspectable. |

## Before/after verification

The first 25 new Python cases were run on the original v1.0.1 source: **21 failed, 4 passed**. The unchanged original acceptance assertions and the new tests pass on v1.0.2; the old conflict fixture was corrected to represent coherent evidence. Total Python suite: 171 passed (143 retained, 28 new). Crew Node suite: 6 passed (4 retained, 2 new). Browser verification uses actual Chromium DOM and the actual FastAPI application through an in-process fetch bridge, not HTTP navigation. The lost-response test injects a client-side failure after actual server dispatch; it does not invent an admission response.

## Integrity policy

`json_boundary.strict_json` rejects duplicate object members, invalid UTF-8, isolated surrogates, non-finite numbers and depth >64. The existing canonical subset for digests remains ASCII keys, safe integers, no floats and depth ≤32. Incoming nonempty request bodies are checked before Pydantic validation; malformed input returns a safe 400/422 JSON diagnostic rather than echoing arbitrary input. `Content-Length` is still required and capped at 256 KiB; the actual received body length is checked too. Browser payload text is submitted literally rather than silently dropping duplicate keys.

`evidence.validate_history` checks event details and digest, bijective observation identity, metadata consistency and derived outcome. If one record is lost or corrupted, knowledge returns `CONTINUITY_UNPROVEN` with `LEDGER_EVIDENCE_INTEGRITY_FAILURE` and dispatch is not admitted. If the binding itself is invalid, direct operation routes return a controlled 409. Timeline returns 409 instead of rendering damaged witnesses as verified. The inbox retains a visible unverified item and continues listing healthy operations. Surviving data is not deleted or regenerated. The HMAC envelope remains local; it does not authenticate a receiver.

No local pair schema migration is necessary. A real pair created with the v1.0.1 package was reopened with v1.0.2; operation ID, binding ID, external key, correlation, digest and confirmed history were preserved, and a repeat dispatch was denied. Back up both stores together before upgrading. Existing historical corruption is reported, not silently repaired.

## Scope and residual limitations

- A coordinated rewrite/deletion of both evidence copies, or a rollback of both stores, may not be detectable. Unkeyed event hashes do not authenticate an attacker-controlled ledger. This is not a tamper-proof external audit log.
- Console decisions and plans are snapshots at inspection, not continuous surveillance or authority. The server still re-evaluates dispatch atomically. External state can change after any read.
- Health remains the two-lookup lineage probe. It does not certify individual evidence. The original v1.0.1 audit regression tests remain active.
- Real Kiro/Crew host, React component integration in that host, live MCP handshake, Docker/public deployment, remote CI and external security/CVE audit are not verified here. The Crew generation controller is exercised independently, not claimed as a host test. The actual competition submission and evidence of Kiro development remain entrant tasks.
