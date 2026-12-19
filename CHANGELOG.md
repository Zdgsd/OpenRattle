# Changelog

All notable changes to this project will be documented in this file.

The format is based [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Experimental, unintegrated Linux process-spawn prototype in src/spawn.rt and a narrow AnTT model for wait-status arithmetic; neither is claimed as verified.
- AGENTS.md and CONTRIBUTING.md with project boundaries, proof-status rules and contributor tasks.
- Contributor issues for the pure tool-call state machine (#1) and reproducible AnTT checks in clean CI (#2).
- The port plan (STRATEGY.md): OpenCode-inspired module boundaries, four rungs, and a library-gap queue.
- The message module at rung 1: the agent vocabulary (Role, Part, Message) and text_of helper.

### Changed

- README, crate-root comments and MODULE.bazel now state that this is an early, independent OpenCode-inspired experiment, not a completed or fully verified agent. The package remains proved = false.
