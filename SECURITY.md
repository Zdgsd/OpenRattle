# Security policy

## Project status

OpenRattle is experimental research software. It is not security-audited and is not intended for production, sensitive repositories or untrusted workspaces.

The current run tool invokes sh -c under the permissions of the user running the agent. There is no complete sandbox, permission system or human approval gate. Do not expose secrets to the process environment or run it against data you cannot afford to lose.

A Rattle or AnTT check does not remove these operational risks. Proof claims are limited by their contracts, trusted base and excluded modules.

## Reporting a vulnerability

Do not publish exploit details, credentials or private data in a public issue. Use GitHub's private vulnerability reporting for this repository if it is enabled. Otherwise contact the repository owner through the contact route on their GitHub profile and include only the minimum information needed to reproduce the problem.

Please include the affected commit, environment, impact and a minimal reproduction when safe to do so. Do not include API keys, private source code or user data.
