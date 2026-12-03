# Aftermath Evidence Desk — Kiro Crew app 1.1.1

Review uncertain agent actions where they belong: inside Kiro Crew. The app is an independent, installable package with a native dashboard page, a read-only backend, a reviewer agent and a skill.

## Install

1. Install Kiro Crew 0.14.0 (or a compatible later host) from https://kiro.dev/docs/crew/installation/.
2. Start the Kiro Aftermath local gateway on the **same machine** as Crew, using the [main project](https://github.com/Opifices/kiro-aftermath), its [judge guide](https://github.com/Opifices/kiro-aftermath/blob/main/JUDGE_TESTING.md), and the [downloadable judge build (`v1.2.0-rc.1`)](https://github.com/Opifices/kiro-aftermath/releases/tag/v1.2.0-rc.1). This app does not bundle or start a second recovery engine; it requires the local Aftermath gateway to be running. The default gateway URL is `http://127.0.0.1:8765`; defaults use the local simulator principal.
3. In Crew's app library, install from this folder (`app.json` at root), trust and enable. The installed UI bundle uses the React and SDK versions supplied by Crew. No npm download or separate web server is required.
4. Open **Aftermath Evidence Desk**. Refresh operations, select one created by Kiro IDE, inspect the plan and timeline, then open a reviewer draft. The agent is selected by the native launcher; the user decides whether to send the draft. No automatic turns or credits.

If using an existing 1.0.2 installation, update/reinstall from the new folder; ensure the old version is not still loaded. If Crew does not support signed owner requests, the backend refuses reads; the offline import remains available. Do not bypass the authentication checks. This app is designed for a personal local Crew; do not install it in a shared or publicly exposed Crew. No real business data or credentials. If the gateway uses non-default settings, configure `AFTERMATH_API_URL`, `AFTERMATH_DEV_SECRET`, `AFTERMATH_TENANT`, `AFTERMATH_PRINCIPAL` in the Crew gateway process environment before starting it. The browser never receives these values.

## What the UI means

- **Local operations** uses `useAppApi()` to call the app's own narrow, signed GET routes. The host starts the Python stdlib backend (`PORT`, loopback, `KIROCREW_PROXY_SECRET`). It validates the documented proxy HMAC and signed owner-session claim, and consumes each claim once in a bounded replay cache; app tokens and agent tools cannot read it. No arbitrary URL, file access or mutation route is exposed.
- The plan is a point-in-time read from the same gateway as IDE. Timeline is a separate historical read, not a distributed atomic snapshot. Refresh explicitly. No displayed preview transfers authority.
- **Import handoff** accepts a local file or pasted JSON and checks the restricted canonical digest and expiry offline. It cannot verify the private HMAC. The draft is refused if the digest does not match or the handoff has expired, including expiry between inspection and clicking.
- `useChatLauncher().openChat({agent, message, autoSend:false})` uses the real host, not a chatbot clone. The agent has `tools: []`. The user may inspect/edit/send the draft; the app never sends automatically.

## Verification

```sh
cd ui
npm run build
npm test
```

The committed bundle is generated from readable source. The main project contains the signed adapter and socket integration tests. On Windows with Kiro Crew `0.14.0` and Aftermath Gateway `1.2.0rc1`, Evidence Desk `1.1.1` inspected shared operation `227f1725-1c73-421a-a37b-f7aec0c14de0`, staged the unsent `aftermath-recovery-reviewer` draft, and ran one authorized read-only review turn with `0` tools executed (`1` dispatch, `1` simulated observation unchanged). The simulator provides local mock effects only—never live vendor proof or official Kiro marketplace status. See the main project's [`JUDGE_TESTING.md`](https://github.com/Opifices/kiro-aftermath/blob/main/JUDGE_TESTING.md) and [`docs/KIRO_ACCEPTANCE.md`](https://github.com/Opifices/kiro-aftermath/blob/main/docs/KIRO_ACCEPTANCE.md).

## Distribution

This independent repository (`https://github.com/Opifices/aftermath-evidence-desk`) mirrors the `crew-app/` subtree of `Opifices/kiro-aftermath` with `app.json`, backend, UI source, compiled `ui/dist/index.mjs`, agent, skill, and MIT license at the repository root. The main Aftermath gateway must still be installed and started separately; do not claim standalone operation, official marketplace listing, or real vendor proof.

Official version-specific references:
- https://github.com/kirodotdev/KiroCrew/blob/v0.14.0/docs/app-kit/getting-started.md
- https://github.com/kirodotdev/KiroCrew/blob/v0.14.0/docs/app-kit/api-reference.md#reverse-proxy-authentication
- https://github.com/kirodotdev/KiroCrew/blob/v0.14.0/docs/app-kit/manifest-reference.md
- https://kiro.dev/docs/crew/apps/publishing/
