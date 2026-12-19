# rattle-agent

An early experiment in building a coding agent in [Rattle](https://github.com/anthropics/rattle), with explicit proof status at each module boundary.

The design is **inspired by [OpenCode](https://github.com/anomalyco/opencode)**. This is an independent project, not an official port, and is not affiliated with or endorsed by the OpenCode maintainers.

## Current state

This is not a runnable, end-to-end coding agent yet.

- The message model defines `Role`, `Part` and `Message`.
- `text_of` collects the text parts of a message.
- `specs/message.antt` contains the corresponding AnTT definition.
- `specs/tool-loop.antt` currently checks a narrow property: whether a tool name appears in a dispatch table. It does **not** implement runtime tool execution, authorization, call/result matching or a complete agent loop.
- The package is deliberately marked `proved = false` in `rattle.toml` and `BUILD.bazel`.

The recorded AnTT run admitted the declarations in the two spec files. That is useful progress, but it is not proof that the Rattle implementation is correct. The package remains unproved, and the runtime tool loop has not been built.

## What we're working toward

The next step is a small, pure tool-call state machine. It should model registered tools, authorization, dispatch, matching results to call IDs, and bounded iteration before any process or network code is added.

The properties worth proving are practical ones: unknown tools cannot run, a result cannot satisfy the wrong call, a call cannot be completed twice, and the loop cannot exceed its configured budget.

The process, provider HTTP and terminal UI will remain explicit external boundaries. They do not become verified merely because the core state machine is.

## Contribute

The first task is open: [design and prove the core tool-call state machine](https://github.com/Zdgsd/rattle-agent/issues/1).

A useful first contribution could be a state-transition table, a review of the proposed invariants, an edge-case test, or an AnTT specification. The project is early enough that a good design review can still change the shape of the implementation.

## Related projects

- [rattle-pm](https://github.com/Zdgsd/rattle-pm) — a lockfile-first package-manager prototype.
- [rattle-json](https://github.com/Zdgsd/rattle-json) — an early JSON package, currently unproved.
- [rattle-doctor](https://github.com/Zdgsd/rattle-doctor) — readiness checks and tooling for the Rattle environment.
