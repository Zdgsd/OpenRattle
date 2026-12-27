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

### Changed

- The Linux preview instructions pin `01ea63a`, which includes the [M0–M5 workspace changes](docs/DEVELOPMENT-PLAN.md#milestones). The [production release gate](docs/DEVELOPMENT-PLAN.md#production-release-gate) remains open.
- Plain and one-shot workspace approvals now require exactly `yes`, matching the full-screen prompt. Surrounding spaces decline the request.
- The full-screen partial restore review displays the proposed replacement and requires reaching the last page before approval.
- Renamed rattle-agent to OpenRattle, including the repository, module, package and OPENRATTLE environment-variable prefix.
- Clarified that OpenRattle is an independent coding-agent experiment, distinct from the Open Rattle community language fork and unrelated to OpenCode's maintainers.
- Corrected the documented implementation status: the REPL and session loop run, while the package and REPL binary remain unproved.
- Distinguished checker-admitted AnTT declarations from implementation-level proof claims.
- Documented the current shell execution boundary and missing sandbox/approval controls.
- Replaced the stale port-plan wording with the current architecture, staged roadmap and verification rules.
