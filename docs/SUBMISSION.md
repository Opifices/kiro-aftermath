# Kiroween 2026 submission checklist

Official source: https://kiroween.devpost.com/rules and https://kiroween.devpost.com/. Checked for this release on 2026-12-01. Deadline: Friday December 4, 2026, 2:00 PM Pacific / 23:00 CET. Recheck official rules immediately before submission; official terms control. Judging runs December 16–January 29, 2027.

Recommended category: Frankenstein. Five equal judging dimensions (20% each): potential impact, technological implementation including actual Kiro use, design, innovation/idea, presentation. Preliminary eligibility includes a functioning project, theme and meaningful use of Kiro. The project must be newly developed within October 30–December 4, 2026; entrant must verify history and eligibility. English materials, public GitHub with OSI-approved license (MIT included) and `.kiro` at root, accessible functional URL/build, public YouTube video under 3 minutes, written explanation of actual Kiro use. Keep access available throughout judging.

## Release gates

- [x] Source, local executable engine, Power configs, `.kiro`, MIT license and judge docs.
- [x] Fixed-scenario public showcase implementation and local verification; Dockerfile supplied.
- [x] Secondary-prize assets: blog and social draft, demo script, optional Crew source and bundle.
- [x] Local MCP SDK (`mcp==1.30.0`, `mcp>=1.10,<2`) stdio handshake (`19` tools discovered) and `scripts/mcp_smoke.py` verified.
- [x] Kiro IDE `1.4.154` live MCP connection, `MOCK_UNSAFE` 6-call recovery demo, `PreToolUse` hook + steering, `tests/test_judge_showcase_contract.py` (`20` tests passed separately), and sanitized screenshots captured in [development log](hackathon/KIRO_DEVELOPMENT_LOG.md).
- [x] Kiro Crew `0.14.0` local `aftermath-evidence-desk` (`1.0.2`) verification (`MATCH`/`MISMATCH`, `HMAC NOT_VERIFIED`, `Mutation authority NONE`) and single `aftermath-recovery-reviewer` execution (`0,09 créditos`).
- [ ] Remaining Kiro acceptance & build sync: run `MOCK_IDEMPOTENT` flow in Kiro IDE, trigger `PostFileSave` property hook (`kernel-properties.json`), run full integrated `pytest` suite (`247` baseline + `20` new tests together), and resynchronize `MANIFEST.sha256` and `release/` wheel.
- [ ] Entrant verifies full hackathon eligibility and October 30–December 4, 2026 project creation dates.
- [ ] Publish main public GitHub repo, deploy showcase HTTPS URL, verify from external device, upload public YouTube video under 3 min.
- [ ] For Crew prize, publish separate public Crew repo and link verified host evidence; otherwise omit Crew prize claim.
- [ ] Publish edited blog/social using truthful experience and required links/hashtag; check conditional prizes.
- [ ] Paste and complete Devpost draft, attach media, confirm category, bonus links and final submission receipt before deadline.

See [prizes](hackathon/PRIZE_CHECKLIST.md), [judge guide](hackathon/JUDGE_GUIDE.md), [Devpost](hackathon/DEVPOST.md) and [script](hackathon/DEMO_SCRIPT.md).
