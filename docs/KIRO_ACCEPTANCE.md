# Live Kiro acceptance — entrant must execute

Install `.[test,mcp]`, launch the local gateway and open the repo in Kiro. Use the root Power or generated workspace MCP config, not both. Check that the actual host discovers all 19 tools. Use the same `local-tenant` / `local-developer` in the console and MCP; defaults match. Do not use real credentials.

Paste into Kiro:

> Use Aftermath tools only. Prepare MOCK_UNSAFE effect.create with unique business ID kiroween-live-001 and payload {"service":"checkout","revision":42}. Dispatch INITIAL with simulate_timeout_after_commit=true. Inspect effect knowledge. Preview SAME_KEY, explain the decision without bypassing it, request an observation and propose recovery. Do not retry if blocked. Report operation_id and evidence validity. Then create a read-only handoff. Repeat with a distinct ID using MOCK_IDEMPOTENT, exercising the admitted same-key retry before observation. Do not make any real external calls.

Expected: transport timeout with UNKNOWN; unsafe retry blocked; independent observation confirms one effect; proposal requires verification of obligations; idempotent same-key retry preserves one effect. Open inbox in browser; inspect identical operation ID and export handoff. Test read-only inspection; no authority transfer.

Open `.kiro/specs/release-safety`, use Kiro to work on a genuine test/documentation or code improvement, and record actual prompts, spec/task updates, diff and test results. Confirm hook loading and trigger the property hook by saving a matching source file; exercise guard with synthetic input only. Capture real screenshots or screen recording. Record Kiro version/date, tool invocation, output and any changes in [development log](hackathon/KIRO_DEVELOPMENT_LOG.md). A configuration file or this prompt alone is not evidence of use.

## Recorded entrant execution status (post-RC1 local sessions)

- **Completed locally (Windows 10, Python 3.13.9, `mcp==1.30.0` with `mcp>=1.10,<2`):**
  - **MCP SDK smoke:** `scripts/mcp_smoke.py` passed (`19` tools discovered, `5` smoke calls).
  - **Kiro IDE `1.4.154` connection & `MOCK_UNSAFE` recovery demo:** workspace `.kiro/settings/mcp.json` connected `aftermath` (`19 tools`), read `aftermath_list_operations`, loaded `recovery-safety.md` steering, triggered `PreToolUse` hook `aftermath-mcp-side-effect-preflight`, and ran the 6-step `MOCK_UNSAFE` recovery flow (`kiro-live-demo-03e6058f` / `8c7c0746-7dd7-4c6c-aa49-728335534638`: `CHANNEL_TIMEOUT`, `UNKNOWN`, `SAME_KEY` `NEED_OBSERVATION`, `EFFECT_CONFIRMED`/`ONE`, `CONTINUE_WITH_EXISTING_EFFECT`, `does_not_authorize_dispatch: true`), verified by resuming read-only in `/demo`.
  - **Kiro IDE `1.4.154` development task:** added task `1.1.1 judge-readiness gates` to `.kiro/specs/release-safety/tasks.md` and `tests/test_judge_showcase_contract.py` (`20` passing `FastAPI TestClient` contract tests, run separately from the `247` RC1 baseline suite).
  - **Kiro Crew `0.14.0` acceptance:** installed `crew-app/` (`aftermath-evidence-desk` `1.0.2`), validated real `/demo` handoff (`MATCH`, `NOT EXPIRED`, `HMAC NOT_VERIFIED`, `Mutation authority NONE`), tampered `operation_id` (`MISMATCH`), and executed `aftermath-recovery-reviewer` once (`0,09 créditos`, read-only recommendation).
- **Still pending:**
  - Running the full `MOCK_IDEMPOTENT` recovery flow from Kiro IDE chat (only `MOCK_UNSAFE` was run in Kiro IDE; not all 19 MCP tools were invoked).
  - Triggering the `PostFileSave` property hook (`kernel-properties.json`) via a source save on `core.py`/`impact.py`, and exercising the `PreToolUse` guard with a synthetic failing case.
  - Integrated full `pytest` run (`247` baseline + `20` new tests) and resynchronizing `MANIFEST.sha256` / `release/` wheel.
  - Public repository/URL publication and final Devpost submission.
