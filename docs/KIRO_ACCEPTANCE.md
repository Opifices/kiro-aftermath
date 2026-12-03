# Native host acceptance — 1.2 RC1

Prior entrant evidence (1.1 RC1): MCP SDK 1.30.0, Kiro IDE 1.4.154 discovered 19 tools, six real MCP calls on a non-idempotent simulated receiver, steering and PreToolUse hook, real Kiro-authored tests; Crew 0.14.0 installed Evidence Desk 1.0.2 and ran the reviewer once. See [development evidence](hackathon/KIRO_DEVELOPMENT_LOG.md). These are historical results, not a claim that the new Crew backend has run on the host.

## One native end-to-end acceptance

1. Back up both original databases. Use the [isolated judge setup](../START_HERE.md) to install and start the candidate on loopback, with a separate pair of judge databases. Never delete existing evidence.
2. Open the repository in Kiro. Import the generated Power folder as printed by setup. Do not register a second workspace MCP. Confirm 19 discovered tools.
3. In Kiro chat, with manual approvals, use the following prompt once (one LLM turn, user-authorized credits):

> Use only Aftermath MCP tools. Prepare a MOCK_UNSAFE effect.create with a fresh unique business ID beginning native-judge-demo and payload {"amount_minor":4200,"currency":"USD"}. Dispatch INITIAL once with simulate_timeout_after_commit=true. Inspect effect knowledge, preview SAME_KEY without executing a second dispatch, request observation, and propose recovery. Report the operation ID. Do not call real providers or retry.

Expected: CHANNEL_TIMEOUT; UNKNOWN; NEED_OBSERVATION and dispatch_authorized false; EFFECT_CONFIRMED/ONE; proposal to verify obligations and continue with existing effect, with retry BLOCK. Use a fresh business ID on each new run.
4. Install/enable `crew-app/` 1.1.1 in local Crew 0.14.0 and sign in as the local dashboard owner. Refresh operations, select the exact ID returned by Kiro. The same operation must be present. Confirm plan knowledge EFFECT_CONFIRMED, validity CURRENT_LOCAL_CHECK, retry preview BLOCK, authority NONE and timeline showing the observed effect. No new dispatch or observation should appear. Verify the app backend has a successful health check, and inspect owner-authenticated GETs; do not weaken authorization if the host refuses them.
5. Click Open reviewer draft. Confirm the actual native chat selects `aftermath-recovery-reviewer`, stages the exact generated message, and does not send automatically. Send once only if explicitly authorized. Verify no tool execution and no mutation authority. Save a screenshot of the real native host, report outcome and credits. If host rejects the backend/launcher, record failure instead of claiming acceptance.
6. Optional: export a current handoff using the existing local diagnostic page or MCP tool. Test offline import match/mismatch and expired launch refusal; no LLM turn needed.

The old public web service is not part of this test build. Do not open the gateway to the Internet. The project still uses simulated receivers, not real financial or cloud APIs.
