# Judge guide — try Aftermath in Kiro

Aftermath extends Kiro, rather than recreating its interface. The downloadable test build is the main evaluation artifact. All receivers are simulated, and the software is free under MIT. No AWS/payment account, hosting service or Aftermath subscription is needed.

**Main source:** https://github.com/Opifices/kiro-aftermath **Crew app:** https://github.com/Opifices/aftermath-evidence-desk **Download:** https://github.com/Opifices/kiro-aftermath/releases/tag/v1.2.0-rc.1 (`Kiro_Aftermath_v1.2.0-rc.1_Judge_Build.zip`, not the retired web showcase).

1. Follow [JUDGE_TESTING.md](../../JUDGE_TESTING.md) and [START HERE](../../START_HERE.md) to prepare the isolated judge build, start the local gateway and import the generated Power into Kiro IDE.
2. Run the exact prompt in [native acceptance](../KIRO_ACCEPTANCE.md). The six real tool calls demonstrate timeout uncertainty, blocked unsafe retry, independent observation of one simulated effect, and a recovery recommendation without another dispatch.
3. Install the [Crew app](../../crew-app/README.md) in local Kiro Crew. Refresh operations and inspect the same operation ID. Open the reviewer draft and optionally send it with your own Kiro account. The application cannot authorize or execute effects.
4. For a no-LLM evaluation, use the optional direct API incident command in START HERE, then inspect the same operation in Crew. This is not a Kiro agent session. The source and test suite are also directly runnable.

If you prefer not to install anything, use the submitted public YouTube demo and [actual host evidence](KIRO_DEVELOPMENT_LOG.md). Evidence of the previous release is distinguished from the current host acceptance; all claims remain limited to the supported simulated contracts.
