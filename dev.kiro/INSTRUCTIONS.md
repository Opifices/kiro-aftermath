# Aftermath — recover uncertain agent actions

When an external tool times out, a Kiro checkpoint cannot tell you whether the external effect happened. Aftermath preserves intent, inspects separate receiver evidence and evaluates recovery without blindly repeating the action.

## Start here

- Use the `reconcile-external-effects` skill for the recovery procedure.
- Ask for **Aftermath incident recovery** or **uncertain external effect** to activate this Power.
- First confirm that the local gateway is available with `aftermath_list_operations`. If it is unavailable, ask the user to start the gateway using the project quickstart. Do not retry an uncertain dispatch.
- For a guided demonstration, ask for a new non-idempotent **simulated** incident and keep tool approvals manual. The judge walkthrough contains an exact prompt.

This Power only supports the two bundled mock receiver contracts. It does not protect arbitrary MCP tools or real cloud/payment operations. Never convert a preview into authorization or use historical evidence as current proof. See `steering/recovery-boundaries.md` for the standing rules. Crew's Evidence Desk reads the same local gateway; it never dispatches effects.
