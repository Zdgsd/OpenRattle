# Changelog

All notable changes to this project will be documented in this file.

The format is based [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Experimental, unintegrated Linux process-spawn prototype in src/spawn.rt and a narrow AnTT model for wait-status arithmetic; neither is claimed as verified.
- AGENTS.md and CONTRIBUTING.md with project boundaries, proof-status rules and contributor tasks.
- Contributor issues for the pure tool-call state machine (#1) and reproducible AnTT checks in clean CI (#2).

### Changed

- README and crate-root comments now state that this is an early, independent OpenCode-inspired experiment, not a completed or fully verified agent. The package remains proved = false.

### Added

- The port plan (STRATEGY.md): opencode's agent into Rattle, four rungs, module by
  module, with the library-gaps queue.
- `message` module at rung 1: the agent's vocabulary (`Role`, `Part`, `Message`) — pure
  data, the first module on the ladder. Contracts and proofs land with the proof loop.