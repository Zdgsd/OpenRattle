# rattle-agent

An early experiment in building a coding agent in [Rattle](https://github.com/anthropics/rattle), with proof status kept explicit instead of implied.

The design is **inspired by [OpenCode](https://github.com/anomalyco/opencode)**. This is an independent project, not an official port, and is not affiliated with or endorsed by the OpenCode maintainers.

## Current state

This is not a runnable, end-to-end coding agent yet. The package is marked `proved = false` in both `rattle.toml` and `BUILD.bazel`.

- The message model defines `Role`, `Part` and `Message`.
- `text_of` collects the text parts of a message.
- `spawn` runs a tool as a child process (fork/execvp/waitpid) — the library gap `library/std` left.
- `tool-loop` is the pure state machine: dispatch (known vs unknown tools), pending calls, completion by id, and a turn budget.
- `specs/message.antt`, `specs/spawn.antt` and `specs/tool-loop.antt` twin those modules in AnTT and check clean (9 declarations admitted, 0 rejected).
- The package is deliberately marked `proved = false` in `rattle.toml` and `BUILD.bazel`.

The latest recorded `rattle-pm check` run admitted the declarations in the message, tool-loop and spawn AnTT files. That is evidence that the checker accepted those specification declarations against the selected AnTT environment. It is **not** proof that the Rattle source implementation is correct, that the specifications capture the intended behavior, or that the package is verified.

## What we're working toward

The tool loop is now written: `src/tool-loop.rt` models registered tools, dispatch, call/result matching and the turn budget as a pure state machine, and its twin in `specs/tool-loop.antt` checks clean. What it needs next is the proof pass, rung 2→3: the four invariants (unknown tools cannot run, a result cannot satisfy the wrong call, a call cannot complete twice, the loop cannot exceed its budget) are stated in the twin but not yet proved of the Rattle code.

The process, provider HTTP and terminal UI will remain explicit external boundaries. They do not become verified merely because the core state machine is.

## Contribute

See [AGENTS.md](AGENTS.md) for instructions to coding agents and [CONTRIBUTING.md](CONTRIBUTING.md) for the review and contribution rules.

The first task is open: [design and specify the core tool-call state machine](https://github.com/Zdgsd/rattle-agent/issues/1). A second task covers [reproducible AnTT checks in clean CI](https://github.com/Zdgsd/rattle-agent/issues/2).

A useful first contribution could be a state-transition table, a review of the proposed invariants, an edge-case test, or an AnTT specification. The project is early enough that a good design review can still change the shape of the implementation.

## Related projects

- [rattle-pm](https://github.com/Zdgsd/rattle-pm) — a lockfile-first package-manager prototype with a local AnTT check command.
- [rattle-json](https://github.com/Zdgsd/rattle-json) — an early JSON package, currently unproved.
- [rattle-doctor](https://github.com/Zdgsd/rattle-doctor) — readiness checks and a context-stable proof harness for the Rattle environment.
