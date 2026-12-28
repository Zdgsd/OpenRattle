# Changelog

All notable changes to OpenRattle are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions will follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html) once the project has tagged releases.

## [Unreleased]

### Added

- The rounded R/terminal/rattle brand icon and a branded README header.
- A staged roadmap with explicit acceptance gates for reproducibility, state-machine proofs, execution safety, coding workflows and evaluation.
- Contributor guidance for human contributors and coding agents.
- Pull-request and issue templates for bugs, feature proposals and proof gaps.
- Code of conduct and security policy.
- The message model (Role, Part, Message) and text extraction helper.
- The provider HTTP boundary, session runtime and terminal REPL.
- A Linux process-spawn prototype used by the runtime, with the FFI boundary still unproved.
- Initial AnTT files for message, spawn and tool-loop declarations.
- [Private Python staging, separate review and rollback](docs/WORKSPACE.md#stage-and-review-python-changes), plus [bounded repair and restart](docs/WORKSPACE.md#repair-a-failing-python-test) with fresh approvals.
- Optional line ranges, filename globs, Python name search and [verification budget reservation](docs/WORKSPACE.md#reserving-time-to-verify).
- Workspace `/map`, `/plan` and `/stage-plan` commands for bounded Python inspection and staged edit scope.
- Opt-in `--compact-context` and `--parallel-reads`, with [Qwen4 35B measurements](benchmark/README.md#m42-and-m43-context) for context and [offline fixtures](benchmark/README.md#m5-bounded-histories) for concurrency. Rebuild the native gate with the CLI.
- [Per-phase usage and stop reasons](docs/WORKSPACE.md#reading-model-usage), including incomplete counts and interrupted requests, with local journal replay.
- [Tool-loop contracts and checked results](docs/TOOL-LOOP-TRANSITIONS.md#history-preservation) for ordered reservations, completion, spending and the next verdict given a matching batch of normal returns. The driver and external effects remain outside this proof.
- [Coding efficiency plan](plans/coding-efficiency.md), [experiment register](benchmark/REGISTER.md) and offline controls for comparing context reduction and prompts to finish. Live calibration remains blocked.

### Changed

- The Linux installer and offline bundle include the [M0–M5 workspace changes](docs/DEVELOPMENT-PLAN.md#milestones), review commands and bundled skill notices. The [production release gate](docs/DEVELOPMENT-PLAN.md#production-release-gate) remains open.
- Interactive requests default to an unlimited tool count. Set `--budget 24` for a finite limit. One-shot and piped requests default to 24, and a single batch remains limited to 64.
- Direct connections default to `qwen4-35b`. Chat Completions retains optional text streaming; Responses and Anthropic Messages use complete replies.
- `/plan` enters read-only mode and refreshes any selected Python checklist. `/plan FILE.py ...` selects files without changing mode. Switch to `/build` before staging.
- Plain and one-shot workspace approvals now require exactly `yes`, matching the full-screen prompt. Surrounding spaces decline the request.
- The full-screen partial restore review displays the proposed replacement and requires reaching the last page before approval.
- Python verification now checks the reviewed executables and invalidates stale results before grading, retry or promotion. Older checkpoints without executable digests need fresh verification.
- `/map` includes unambiguous absolute and package-relative Python import aliases and their referencing scopes.
- Renamed rattle-agent to OpenRattle, including the repository, module, package and OPENRATTLE environment-variable prefix.
- Clarified that OpenRattle is an independent coding-agent experiment, distinct from the Open Rattle community language fork and unrelated to OpenCode's maintainers.
- Corrected the documented implementation status: the REPL and session loop run, while the package and REPL binary remain unproved.
- Distinguished checker-admitted AnTT declarations from implementation-level proof claims.
- Documented the current shell execution boundary and missing sandbox/approval controls.
- Replaced the stale port-plan wording with the current architecture, staged roadmap and verification rules.

### Fixed

- Malformed gate commands now stop with exit 1. An invalid batch limit leaves the preceding batch untouched. The workspace rejects incomplete replies, including a valid prefix from a failed worker.
- Interrupted parallel reads clear stale edit context. A late result cannot satisfy a different read in the local collector solely because the provider reused a call ID.
