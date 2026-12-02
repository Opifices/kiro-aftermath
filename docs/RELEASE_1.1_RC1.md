# 1.1 Release Candidate 1 — invariant-based re-audit

This is a candidate for the local Kiroween simulator, not a universal correctness or production certification. The prior v1.0.3 audit identified eight findings, with KA-101 the release blocker. The new acceptance suite was created before the remediation; 23 of the first 30 Python cases failed on unmodified v1.0.3, seven passed. The following dispositions refer to observed cases only.

| ID | Disposition | Acceptance evidence |
|---|---|---|
| KA-101 | Shared frozen decision context; all inspections (including reconciliation observation) reduced before either decision | 8 validity combinations, transient SQLite open error, previous late invalidation cases, reconciliation regression |
| KA-106 | Validate all discoverable receiver effect field types; reject malformed data at read/observe/dispatch, verify exact claims | Four BLOB mutations and three claim mutations; no additional effect; previous controls retained |
| KA-103 | Check every member against aggregate owner before reading or signing | Corrupt case and checkpoint reference tests |
| KA-102 | New versioned aggregate digest witnesses; missing legacy witness explicitly unverified | Deletion/substitution tests; missing witness prevents positive completeness; legacy pairs reopened |
| KA-104 | Strict persisted JSON and member list validation | Seven corrupt forms rejected with typed 409 |
| KA-105 | Offset-aware timestamp syntax and text shape; durable order retained | Six invalid timestamp variants and two metadata cases, prior backward-clock regressions |
| KA-108 | Runtime error responses documented | OpenAPI 404/410/411/413 assertions and generated schema equality |
| KA-109 | Strict raw Crew parser before digest | Seven additional Node tests; duplicate (including escaped), float/exponent, unsafe integer, surrogate and Unicode positive control |

Additional structural work: absence of persistent signing material does not cause silent regeneration in an existing store; current process refuses changed material. Explicit key configuration is a separate trust source. Aggregate witnesses are unkeyed local consistency records, not externally anchored evidence. A valid replacement of signing material across restart or coordinated alteration of all related records cannot be universally detected. Legacy cases/checkpoints lacking witnesses are marked `ORIGINAL_MEMBERSHIP_UNVERIFIED`; legacy certificates can no longer claim complete observed membership. The additive table is created on startup, with no destructive migration or retroactive witnesses. Backup both stores; do not downgrade after new writes.

## Verification

- 247 Python tests (198 previous cases, 49 additional); the release version assertion was updated for the RC identifiers without changing behavioral assertions.
- 13 Node tests, Crew bundle rebuilt; no actual Crew host.
- 720 abstract admission contexts plus all eight reduction-validity combinations and differing knowledge checks. Eight deliberately harmful source mutants detected. Coverage of the isolated `decision.py`: 50/50 statements, 22/22 branch destinations, 100%. Whole-suite coverage attempt timed out; no full-product coverage or mutation score claimed.
- Six abrupt independent process exits (`os._exit`) across three commit boundaries and both contracts; real SQLite writer contention. These are not filesystem power-loss tests or a complete crash/lock matrix.
- Chromium real DOM with in-process FastAPI bridge passed. A separate real Uvicorn/HTTPX loopback check passed for both contracts. Chromium navigation over HTTP was attempted and blocked by `ERR_BLOCKED_BY_ADMINISTRATOR`; do not claim a browser-over-socket result.
- Real source-created v1.0.0, v1.0.1, v1.0.2 and v1.0.3 store pairs reopened with installed RC wheel, multiple attempts, denial, observation, handoff and legacy aggregates. Five identity fields, handoff and evidence preserved; repeat dispatch denied. Old aggregate completeness deliberately downgraded to unverified.
- Public fixed scenarios, API schema parity, 19 MCP registrations, recovery demo, wheel and manifest checked. SDK and real Kiro/Crew hosts unavailable. No Docker/public URL or cross-platform CI certification.

The audit is systematic within the defined cases, not exhaustive. See `VERIFICATION_MATRIX.md` and `verification_report.json` for scope and residual gates. Do not mark the entrant's host execution, eligibility or publication complete until actually done.
