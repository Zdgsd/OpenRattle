# Changelog

All notable changes to this project will be documented in this file.

The format is based [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed

- Renamed rattle-agent to **OpenRattle** (repo, module, package, env prefix OPENRATTLE_*). The rename is cosmetic; proof status is unchanged (still rung 1, proved = false).

### Added

- `src/provider.rt` (rung 1): the network boundary — the OpenAI chat-completions wire in plain HTTP, `content_of` reads reply text, `tool_call_parts` reads tool calls, with a `[call ...]` text-dialect fallback for models without a tool wire.
- `src/session.rt` (the runtime): `user_turn` wires provider, tool-loop and spawn into one conversation — ask, show, serve calls, feed results back, answer in text. `default_tools` offers `run` (sh) and `read` (cat).
- `src/main.rt` and the `repl` binary: the agent REPL over the model, the tool loop and the tools, configured by `RATTLE_AGENT_URL`, `RATTLE_AGENT_MODEL`, `RATTLE_AGENT_KEY`, `RATTLE_AGENT_SYSTEM` and `RATTLE_AGENT_BUDGET`.
- Experimental, unintegrated Linux process-spawn prototype in src/spawn.rt and a narrow AnTT model for wait-status arithmetic; neither is claimed as verified.
- AGENTS.md and CONTRIBUTING.md with project boundaries, proof-status rules and contributor tasks.
- Contributor issues for the pure tool-call state machine (#1) and reproducible AnTT checks in clean CI (#2).
- The port plan (STRATEGY.md): OpenCode-inspired module boundaries, four rungs, and a library-gap queue.
- The message module at rung 1: the agent vocabulary (Role, Part, Message) and text_of helper.

### Changed

- README, crate-root comments and MODULE.bazel now state that this is an early, independent OpenCode-inspired experiment, not a completed or fully verified agent. The package remains proved = false.
