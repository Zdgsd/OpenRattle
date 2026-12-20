# Changelog

All notable changes to OpenRattle are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions will follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html) once the project has tagged releases.

## [Unreleased]

### Added

- A staged roadmap with explicit acceptance gates for reproducibility, state-machine proofs, execution safety, coding workflows and evaluation.
- Contributor guidance for human contributors and coding agents.
- Pull-request and issue templates for bugs, feature proposals and proof gaps.
- Code of conduct and security policy.

### Changed

- Clarified that OpenRattle is an independent coding-agent experiment, distinct from the Open Rattle community language fork and unrelated to OpenCode's maintainers.
- Corrected the documented implementation status: the REPL and session loop run, while the package and REPL binary remain unproved.
- Distinguished checker-admitted AnTT declarations from implementation-level proof claims.
- Documented the current shell execution boundary and missing sandbox/approval controls.
