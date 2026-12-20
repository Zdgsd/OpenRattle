# rattle-agent

[![Stars](https://img.shields.io/github/stars/Zdgsd/rattle-agent?style=social)](https://github.com/Zdgsd/rattle-agent) [![Rung 1](https://img.shields.io/badge/proved-rung%201-yellow)](#current-state) [![Rattle](https://img.shields.io/badge/rattle-agent-experiment-blue)](https://github.com/anthropics/rattle)

An early experiment in building a coding agent in [Rattle](https://github.com/anthropics/rattle), with proof status kept explicit instead of implied.

The design is **inspired by [OpenCode](https://github.com/anomalyco/opencode)**. This is an independent project, not an official port, and is not affiliated with or endorsed by the OpenCode maintainers.

## Current state

The agent runs. `bazel build //:repl` gives a REPL that talks to a model over plain HTTP, runs its tool calls as child processes, and feeds the results back — until it answers or the budget runs out. The package is still marked `proved = false` in both `rattle.toml` and `BUILD.bazel`: the runtime is rung 1, and the proofs come with the proof loop.

- The message model defines `Role`, `Part` and `Message`.
- `text_of` collects the text parts of a message.
- `spawn` runs a tool as a child process (fork/execvp/waitpid) — the library gap `library/std` left.
- `tool-loop` is the pure state machine: dispatch (known vs unknown tools), pending calls, completion by id, and a turn budget.
- `provider` is the network boundary: the OpenAI chat-completions wire in plain HTTP, `content_of` reads reply text, `tool_call_parts` reads tool calls — with a text-dialect fallback (`[call ...]` annotations) for models that have no tool wire yet.
- `session` (the runtime) wires provider, tool-loop and spawn into one conversation: `user_turn` asks, shows, serves calls, feeds results back, and answers in text.
- `src/main.rt` is the REPL binary: `RATTLE_AGENT_URL`, `RATTLE_AGENT_MODEL`, `RATTLE_AGENT_KEY`, `RATTLE_AGENT_SYSTEM` and `RATTLE_AGENT_BUDGET` name the endpoint and budget.
- `specs/message.antt`, `specs/spawn.antt` and `specs/tool-loop.antt` twin the first three modules in AnTT and check clean (9 declarations admitted, 0 rejected).

Verified against a live local model (llama-server, `qwythos-35b`): a text-only turn answers; a `run` turn spawns `sh`, reports exit and stdout; a `read` turn shows a file; and a second turn recalls what the first turn read. The latest recorded `rattle-pm check` run admitted the message, tool-loop and spawn declarations — evidence the checker accepted those specifications, **not** proof that the implementation is correct.

## What we're working toward

The tool loop is written and the runtime runs it end-to-end: `src/tool-loop.rt` models registered tools, dispatch, call/result matching and the turn budget as a pure state machine, and its twin in `specs/tool-loop.antt` checks clean. What the loop needs next is the proof pass, rung 2→3: the four invariants (unknown tools cannot run, a result cannot satisfy the wrong call, a call cannot complete twice, the loop cannot exceed its budget) are stated in the twin but not yet proved of the Rattle code.

The provider, the runtime and the terminal UI will remain explicit external boundaries. They do not become verified merely because the core state machine is.

## Contribute

See [AGENTS.md](AGENTS.md) for instructions to coding agents and [CONTRIBUTING.md](CONTRIBUTING.md) for the review and contribution rules.

**Try it from a fresh clone** — the tool needs it, and ten real users do more for this project than a hundred stars. Clone, `bazel build //:repl`, point `RATTLE_AGENT_URL` at any OpenAI-wire server, and tell it what to do. If the build or the first turn surprises you, that is a bug worth an issue: the fresh-clone path is the one nobody tests until someone else walks it.

The first task is open: [design and specify the core tool-call state machine](https://github.com/Zdgsd/rattle-agent/issues/1). A second task covers [reproducible AnTT checks in clean CI](https://github.com/Zdgsd/rattle-agent/issues/2).

A useful first contribution could be a state-transition table, a review of the proposed invariants, an edge-case test, or an AnTT specification. The project is early enough that a good design review can still change the shape of the implementation.

## Related projects

- [rattle-pm](https://github.com/Zdgsd/rattle-pm) — a lockfile-first package-manager prototype with a local AnTT check command.
- [rattle-json](https://github.com/Zdgsd/rattle-json) — an early JSON package, currently unproved.
- [rattle-doctor](https://github.com/Zdgsd/rattle-doctor) — readiness checks and a context-stable proof harness for the Rattle environment.