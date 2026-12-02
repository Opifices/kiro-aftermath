# Aftermath Evidence Desk — Kiro Crew companion

An optional read-only incident review app for Kiro Crew. Export a handoff from the Ghost Operations Lab and paste it here. It checks the restricted JSON digest and expiry locally, shows historical knowledge and validity at issuance, and prepares a cautious review prompt for the bundled reviewer agent. It deliberately cannot authenticate the HMAC without the source secret, observe live receiver state, authorize a mutation or dispatch anything. The user manually copies the prompt into the reviewer chat.

## Install and test

Install and run Kiro Crew using https://kiro.dev/docs/crew/. In its App Store, install from this folder (the folder containing `app.json`), enable it, and open **Aftermath Evidence Desk** in the sidebar. The committed `ui/dist/index.mjs` uses the host-provided React and App SDK UI components; no third-party npm runtime is bundled. If rebuilding, run `cd ui`, `npm run build`, `npm test` (Node 22 recommended). The manifest follows the current documented Crew app shape, with the entry `dist/index.mjs` under `ui/`.

Live Crew acceptance (required before claiming prize eligibility): export a valid handoff from the local v1.0 console, verify digest consistency, modify the operation ID without recomputing the digest and verify mismatch, check expiry, then copy the review prompt into the `aftermath-recovery-reviewer` agent. Capture the actual dashboard and reviewer response. Verify that no network/dispatch action is performed by the page. If the installed Crew version interprets the UI entry differently, consult its manifest diagnostics; do not claim installation until it works.

## Release and prize

The JavaScript module and its independent tests are included, but the live Crew host is not available in the release build environment. Publish this directory as its own public GitHub repository (including LICENSE, app.json, agent, skill, source and committed bundle), or use a public subdirectory URL if Devpost accepts it. Run the above live acceptance before selecting Best Kiro Crew App. Do not submit a host screenshot or claim host execution that did not occur.

Docs: https://kiro.dev/docs/crew/apps/build-first-app/ · https://kiro.dev/docs/crew/apps/manifest/ · https://kiro.dev/docs/crew/apps/publishing/

## 1.0.2 import boundary

The raw JSON parser rejects duplicate decoded keys, decimal/exponent number lexemes, unsafe integers, unpaired surrogates and excessive nesting before canonicalizing the payload. This deliberately aligns the supported payload subset with the gateway. Digest consistency still does not verify the private HMAC; the app remains read-only. Thirteen Node tests passed; the React/Crew host remains unverified.
