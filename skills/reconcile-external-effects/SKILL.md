---
name: reconcile-external-effects
description: Investigate uncertain external effects through Kiro Aftermath, without treating agent text as proof or retrying blindly.
---

# Reconcile external effects

Use this skill only when the user is working with an external operation supported by a configured Aftermath adapter. The bundled reference supports **a local simulated provider only**.

1. Call `aftermath_prepare_effect` **before** the first protected mutation to obtain a stable operation ID and correlation token.
2. Submit the mutation through `aftermath_request_dispatch`; do not use another route or reuse direct provider credentials to bypass its admission logic.
3. If the response times out, retain `UNKNOWN` as knowledge of the remote effect. A timeout does **not** mean failed.
4. Call `aftermath_inspect_effect`, then `aftermath_request_observation` when permitted. Interpret observed facts according to their provenance: mock results are not real vendor attestations.
5. Use `aftermath_preview_action` to assess a proposed reattempt; it is never a dispatch authorization by itself.
6. Only call `aftermath_request_dispatch` for an action authorized by the service. Never invent a new remote idempotency key after an uncertain send.
7. If a provider cannot prove what happened, report the remaining uncertainty and request human review rather than asserting the problem is fixed.

**Boundary:** This reference Power must not be used for production finance, infrastructure or third-party mutations. The actual vendor adapters and trust assumptions described in the specification are **not implemented** in the example package.

Inspect `evidence_validity` separately from `historical_knowledge`. If continuity is unproven, stop and request review; a historical confirmation cannot justify continuation. An exact orphaned witness may be recovered via `aftermath_recover_uncertain_dispatch` only as an explicit user-authorized local recovery step, without asserting absence. Use `aftermath_get_timeline`, `aftermath_get_receipt`, and `aftermath_get_handoff` to inspect evidence. No production receiver is supported.
