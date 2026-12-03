# Try Aftermath in Kiro

**You can rewind your code. You cannot rewind the world.**

When a tool times out after an external action, repeating it can duplicate the effect. Aftermath gives Kiro agents a recovery workflow based on independent receiver evidence, and gives Kiro Crew a native, read-only incident desk.

This is the downloadable Kiroween test build. Two simulated receiver contracts are supported. No real payment/cloud API is called, no AWS account is needed, and no separate public web app is involved.

## 1. Prepare and start

Extract the complete ZIP. Install Python 3.11+ and the official [Kiro IDE](https://kiro.dev/downloads/) and [Kiro Crew](https://kiro.dev/docs/crew/installation/) if needed. Open a terminal in the extracted `kiro-aftermath` directory.

```sh
python scripts/judge_setup.py prepare
python scripts/judge_setup.py start
```

On macOS/Linux, use `python3` if `python` is unavailable; on Windows, `py -3` also works. The first command installs the bundled wheel and its dependencies from the normal Python package index in a private virtual environment. It prints two exact import paths. No PATH edit, shell activation, administrator permission or global Kiro setting edit is required. Leave the second command running. If port 8765 is occupied, stop the previous local gateway first; the script never kills a process or deletes evidence.

## 2. Open Kiro IDE

Open the extracted project as a workspace. In Powers, choose **Add Custom Power → Import power from a folder**, then select the generated `.aftermath-judge/power` folder printed by setup. It uses a bare Python launcher inside the Power to invoke this build's isolated interpreter. Do not enable a second Aftermath MCP registration. If Power import is not available in your host, use the generated `.aftermath-judge/workspace-mcp.json` as a manual workspace MCP entry (merge, do not overwrite existing configuration), and disable the Power registration; that fallback uses the absolute interpreter path directly. Allow the Power's MCP tools, keeping manual tool approvals. Paste this prompt into Kiro chat:

> Use the Aftermath Power for incident recovery. Prepare a MOCK_UNSAFE operation with a fresh unique business ID and payload {"revision":42}. Dispatch INITIAL exactly once with simulate_timeout_after_commit=true. Inspect its effect knowledge. Preview SAME_KEY without executing it. Request an independent observation and propose recovery. Report the operation ID, transport, knowledge, preview verdict, observed multiplicity and suggested next steps. Never dispatch again or call a real provider.

Expected sequence: `CHANNEL_TIMEOUT` → `UNKNOWN` → `NEED_OBSERVATION` → `EFFECT_CONFIRMED / ONE` → `BLOCK` for another dispatch. Keep the operation ID. This is an actual Kiro tool workflow, not a replay of a prerecorded chat. An LLM turn requires your Kiro account and available quota; no paid Aftermath service is required.

## 3. Open Kiro Crew

In the Crew Apps Library, install from the printed `crew-app` folder. Trust and enable the app, then open **Aftermath Evidence Desk** from the sidebar as the local dashboard owner. Refresh operations, inspect the operation ID reported by Kiro, and open the reviewer draft. It should open the native reviewer chat without sending a message. Sending is optional. Do not give the reviewer execution tools.

## Evaluate without an LLM turn

With the local gateway running, use this optional direct API exercise to populate the same Crew operations list. It creates exactly one simulated incident, not an actual Kiro agent session:

```sh
python scripts/judge_sample.py --create-mock-incident
```

No model request is made. Inspect the printed operation in Crew. For full source, downloadable build (`v1.2.0-rc.1`), independent Crew repository ([Opifices/aftermath-evidence-desk](https://github.com/Opifices/aftermath-evidence-desk)), native host acceptance (`operation_id: 227f1725-1c73-421a-a37b-f7aec0c14de0` on Kiro IDE 1.4.154 & Kiro Crew 0.14.0), and limits, see [JUDGE_TESTING.md](JUDGE_TESTING.md), [README](README.md), [judge guide](docs/hackathon/JUDGE_GUIDE.md), [native acceptance](docs/KIRO_ACCEPTANCE.md), and [recorded development evidence](docs/hackathon/KIRO_DEVELOPMENT_LOG.md).

Stop the gateway with Ctrl+C. Keep the two judge databases together in `.aftermath-judge/data/` if you want to resume; never delete one to force a retry. The project is MIT licensed and independent of Kiro/AWS.
