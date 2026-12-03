# Judge testing — Kiro Aftermath

**You can rewind your code. You cannot rewind the world.**

Aftermath runs natively in Kiro IDE and Kiro Crew. This downloadable test build uses two local simulated receiver contracts. It does not call real payment or cloud APIs. There is no separate hosted web application, AWS account requirement or paid Aftermath service.

- **Main repository:** https://github.com/Opifices/kiro-aftermath
- **Independent Crew repository:** https://github.com/Opifices/aftermath-evidence-desk
- **Downloadable judge build (`v1.2.0-rc.1`):** https://github.com/Opifices/kiro-aftermath/releases/tag/v1.2.0-rc.1 (`Kiro_Aftermath_v1.2.0-rc.1_Judge_Build.zip`)

## 1. Start the local test build

Requirements: Python 3.11+, [Kiro IDE](https://kiro.dev/downloads/) and [Kiro Crew](https://kiro.dev/docs/crew/installation/). The recorded host acceptance used Windows, Python 3.13.9, Kiro IDE 1.4.154 and Kiro Crew 0.14.0. Other host versions/platforms are not claimed to have been tested natively.

Download and extract the complete judge release ZIP. Open a terminal in the extracted `kiro-aftermath` directory:

```sh
python scripts/judge_setup.py prepare
python scripts/judge_setup.py start
```

On Windows, `py -3` can be used to invoke the script if needed; the generated Power needs a verified bare Python executable on the host's PATH. On macOS/Linux, use `python3` if necessary. Preparation installs the bundled wheel and dependencies into an isolated environment, requires access to the normal Python package index, and prints the Power and Crew import paths. Keep the gateway terminal open. If port 8765 is already occupied, deliberately stop the previous local gateway before starting this one. Do not delete either database or expose the gateway to the internet.

## 2. Reproduce the native incident in Kiro IDE

Open the extracted project as a workspace. In Powers, choose **Add Custom Power → Import power from a folder** and select the generated `.aftermath-judge/power` folder. This is the prepared local Power, not the raw root folder. Keep manual tool approvals enabled. Do not simultaneously register the workspace MCP fallback. See `START_HERE.md` for fallback instructions.

Paste this prompt into Kiro chat:

> Use only Aftermath MCP tools through the installed Kiro Power. Prepare a MOCK_UNSAFE effect.create with a fresh unique business ID beginning native-judge-demo and payload {"amount_minor":4200,"currency":"USD"}. Dispatch INITIAL once with simulate_timeout_after_commit=true. Inspect effect knowledge, preview SAME_KEY without executing a second dispatch, request observation, and propose recovery. Report the operation ID and summarize the results in English. Do not call real providers or retry.

Expected results:

| Stage | Expected result |
|---|---|
| Initial dispatch | CHANNEL_TIMEOUT after simulated commit |
| Inspect | UNKNOWN; no observation yet |
| SAME_KEY preview before observation | NEED_OBSERVATION; dispatch_authorized: false |
| Independent local receiver observation | EFFECT_CONFIRMED; multiplicity ONE |
| Recovery | VERIFY_BUSINESS_OBLIGATIONS / CONTINUE_WITH_EXISTING_EFFECT; same-key preview BLOCK; no automatic execution |

Retain the generated operation ID. The incident should have one recorded dispatch attempt and one simulated observed effect. The preview/proposal is not permission to dispatch. A Kiro model turn requires a Kiro account and available quota; no paid Aftermath subscription is required.

## 3. Review the same incident in Kiro Crew

In local Crew Apps Library, install from the `crew-app` folder printed by setup (the folder containing `app.json`) or from the [independent Crew repository](https://github.com/Opifices/aftermath-evidence-desk). Trust and enable the application. Open **Aftermath Evidence Desk** from the sidebar as the local dashboard owner. Refresh operations, search for your operation ID and inspect the assessment and historical timeline. Expect `EFFECT_CONFIRMED`, `CURRENT_LOCAL_CHECK`, `BLOCK` and mutation authority `NONE`. Select **Open reviewer draft**. The specialist `aftermath-recovery-reviewer` should open with the incident context prefilled, unsent. Sending the message is optional and uses your Kiro account quota. Do not give the reviewer execution tools. The reviewer should distinguish local simulator evidence from actual vendor proof and identify remaining human checks.

## Optional evaluation without model requests

With the local gateway running, in another terminal at the project root:

```sh
python scripts/judge_sample.py --create-mock-incident
```

This invokes the same recovery engine directly over the local API, creates one mock incident and prints its operation ID and recovery verdicts. It is not a Kiro agent session. Inspect that operation in Crew and open its native reviewer draft without sending. This exercises the recovery engine and app without making an LLM request; the actual Power-driven workflow is recorded in the submission video and host acceptance documentation.

## Evaluation evidence and limits

The recorded native demo was executed on Windows with Python 3.13.9, Kiro IDE 1.4.154 (`kiro-aftermath` Power `1.2.0-rc.1`), Kiro Crew `0.14.0` (Aftermath Evidence Desk `1.1.1`), Aftermath Gateway `1.2.0rc1`, and MCP SDK `1.30.0`. For operation `227f1725-1c73-421a-a37b-f7aec0c14de0` (`native-judge-demo-20260731-001`), the gateway recorded `1` dispatch attempt (`CHANNEL_TIMEOUT` after simulated commit), `1` independent local receiver observation (`EFFECT_CONFIRMED`, `ONE`), `0` retries (`BLOCK`), a staged unsent native Crew reviewer draft, and `1` authorized read-only review turn (`0` tools executed by `aftermath-recovery-reviewer`).

The demo uses a simulated receiver, not a real vendor. A local observation is not live vendor attestation, a signed vendor receipt or proof that a business goal is complete. Aftermath does not claim production certification or universal exactly-once execution. See `docs/KIRO_ACCEPTANCE.md` and `docs/hackathon/KIRO_DEVELOPMENT_LOG.md` for evidence. Stop the gateway with Ctrl+C; preserve both local databases together.
