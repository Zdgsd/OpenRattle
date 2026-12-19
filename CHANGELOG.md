# Changelog

All notable changes to this project will be documented in this file.

The format is based [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- The port plan (STRATEGY.md): opencode's agent into Rattle, four rungs, module by
  module, with the library-gaps queue.
- `message` module at rung 1: the agent's vocabulary (`Role`, `Part`, `Message`) — pure
  data, the first module on the ladder. Contracts and proofs land with the proof loop.