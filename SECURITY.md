# Security policy

## Project status

OpenRattle is experimental research software. It is not security-audited and is not intended for production, sensitive repositories or untrusted workspaces.

The [workspace agent](docs/WORKSPACE.md#execution-limits) lets a model read visible project files and sends results and saved notes to the configured provider. Keep secrets out of the project. Edits and Python test runs require interactive approval. A single-file rename is atomic, but file comparison and replacement are separate operations. The test boundary relies on Linux namespaces, Bubblewrap, the host runtime and an approved copy of visible Python sources. Treat both projects and the OpenRattle installation as trusted. Local case records are private, mutable data; they cannot certify provenance.

Use a trusted terminal for review. Read the full diff and type each approval yourself. The optional `--astra` route trusts the local OpenCode service and its Xingchi configuration. Keep its registration file private. Direct connections send `OPENRATTLE_KEY` to the selected model endpoint when set. Never include secrets in `--ask` arguments, chat or notes.

Interactive sessions have no total tool count cap by default. Repeated model requests can incur charges. Use `--budget N` to limit attempts, Ctrl-C to interrupt, and provider-side spending controls for a monetary limit. `--ask` and pipes default to 24 attempts. A bundled skill cannot approve an operation.

The separate benchmark REPL (`//:repl`) invokes `sh -c` under the user's permissions. It lacks workspace confinement and human approval. Keep secrets out of that process environment and run it only in a disposable, isolated fixture.

A Rattle or AnTT check does not remove these operational risks. Proof claims are limited by their contracts, trusted base and excluded modules.

## Reporting a vulnerability

Do not publish exploit details, credentials or private data in a public issue. Use GitHub's private vulnerability reporting for this repository if it is enabled. Otherwise contact the repository owner through the contact route on their GitHub profile and include only the minimum information needed to reproduce the problem.

Please include the affected commit, environment, impact and a minimal reproduction when safe to do so. Do not include API keys, private source code or user data.
