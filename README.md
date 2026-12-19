# rattle-agent

An early experiment in building a coding agent in [Rattle](https://github.com/anthropics/rattle), with proof status kept explicit instead of implied.

The design is **inspired by [OpenCode](https://github.com/anomalyco/opencode)**. This is an independent project, not an official port, and is not affiliated with or endorsed by the OpenCode maintainers.

## Current state

This is not a runnable, end-to-end coding agent yet. The package is marked `proved = false` in both `rattle.toml` and `BUILD.bazel`.

- **Message layer:** `Role`, `Part` and `Message` are defined; `text_of` collects text parts. The corresponding AnTT definition is in `specs/message.antt`.
- **Tool-loop spec:** `specs/tool-loop.antt` checks a narrow property: whether a tool name appears in a dispatch table. It does not implement runtime tool execution, authorization, call/result matching or a complete agent loop.
- **Process prototype:** `src/spawn.rt` contains an experimental Linux FFI implementation using `fork`, `execvp` and `waitpid`. It is marked `partial` and `unconfined`, is not exported by `src/lib.rt`, and is not claimed as proved.
- **Process spec:** `specs/spawn.antt` states arithmetic properties of Linux wait-status decoding. AnTT admitting those declarations does not establish that the process-spawn implementation satisfies them.

The latest recorded `rattle-pm check` run admitted the declarations in the message, tool-loop and spawn AnTT files. That is evidence that the checker accepted those specification declarations against the selected AnTT environment. It is **not** proof that the Rattle source implementation is correct, that the specifications capture the intended behavior, or that the package is verified.

## What we're working toward

The next step is a small, pure tool-call state machine. It should model registered tools, authorization, dispatch, matching results to call IDs, and bounded iteration before any provider or TUI code is added.

The properties worth proving are practical ones: unknown tools cannot run, a result cannot satisfy the wrong call, a call cannot be completed twice, and the loop cannot exceed its configured budget.

Process execution, provider HTTP and the terminal UI will remain explicit external boundaries. They do not become verified merely because the core state machine is.

## Contribute

See [AGENTS.md](AGENTS.md) for instructions to coding agents and [CONTRIBUTING.md](CONTRIBUTING.md) for the review and contribution rules.

The first task is open: [design and specify the core tool-call state machine](https://github.com/Zdgsd/rattle-agent/issues/1). A second task covers [reproducible AnTT checks in clean CI](https://github.com/Zdgsd/rattle-agent/issues/2).

A useful first contribution could be a state-transition table, a review of the proposed invariants, an edge-case test, or an AnTT specification. The project is early enough that a good design review can still change the shape of the implementation.

## Related projects

- [rattle-pm](https://github.com/Zdgsd/rattle-pm) — a lockfile-first package-manager prototype with a local AnTT check command.
- [rattle-json](https://github.com/Zdgsd/rattle-json) — an early JSON package, currently unproved.
- [rattle-doctor](https://github.com/Zdgsd/rattle-doctor) — readiness checks and a context-stable proof harness for the Rattle environment.
