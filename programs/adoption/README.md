# Organizational adoption package

For a team lead, platform engineer, research group or teacher deciding whether to use osel inside an
organization. It links to the user docs rather than repeating them, and adds what an internal review needs.
osel is **alpha** software (0.1.0a3). No organization is known to use it in production; this package exists to
make a first internal evaluation easy and honest.

| Topic | File |
|---|---|
| Installation and version pinning | [installation.md](installation.md) |
| CI integration | [ci-integration.md](ci-integration.md) |
| Security and privacy | [security-privacy.md](security-privacy.md) |
| Data handling | [data-handling.md](data-handling.md) |
| Reproducibility | [reproducibility.md](reproducibility.md) |
| Example organizational workflow | [example-workflow.md](example-workflow.md) |
| Adoption checklist | [adoption-checklist.md](adoption-checklist.md) |
| Internal evaluation template (for your decision memo) | [internal-evaluation-template.md](internal-evaluation-template.md) |
| Support and escalation | [support-escalation.md](support-escalation.md) |

**One sentence to carry into every review:** osel runs locally with the privileges of whoever runs it, and it
imports and executes any Python a config names. It is **not a sandbox** and provides no isolation.
