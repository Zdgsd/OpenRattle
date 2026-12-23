# OpenRattle Agent

<p align="center">
  <img src="assets/branding/openrattle-icon.svg" alt="OpenRattle Agent symbol" width="112">
</p>

<p align="center">
  <strong>A coding agent built with Rattle.</strong><br>
  An independent research prototype for machine-checkable control of AI tool execution.
</p>

<p align="center">
  <a href="https://github.com/Zdgsd/OpenRattle/actions/workflows/specs.yml"><img src="https://img.shields.io/github/actions/workflow/status/Zdgsd/OpenRattle/specs.yml?branch=main&label=AnTT%20checks" alt="AnTT checks"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/Zdgsd/OpenRattle" alt="Apache 2.0 license"></a>
  <a href="https://github.com/Zdgsd/OpenRattle/commits/main"><img src="https://img.shields.io/github/last-commit/Zdgsd/OpenRattle" alt="Last commit"></a>
</p>

OpenRattle is a terminal coding-agent experiment implemented around a Rattle control layer. A model proposes tool calls; deterministic program logic validates and tracks those calls before they reach external effects.

The central question is narrow:

> Can a coding agent make its own tool-execution rules explicit, testable, and progressively machine-checkable?

This is research software, not a claim that an LLM is correct or that the whole agent is formally verified.

## What it does today

The current REPL connects to an OpenAI-compatible chat-completions endpoint, processes tool requests, runs a command, reads a file, returns tool output, and continues the conversation.

| Component | Current state | Boundary |
|---|---|---|
| Message model | Implemented | Rattle source; core proof work |
| Tool-call state machine | Implemented | Rattle source; core proof work |
| Provider | Prototype | Network/protocol boundary; excluded from the proved library target |
| Session | Runnable prototype | Runtime orchestration; excluded from the proved library target |
| Process runner | Prototype | Linux FFI and shell execution; excluded from the proved library target |
| REPL binary | Runnable prototype | Configured unproved |
| Whole package | **Unproved** | The package manifest remains `proved = false` |

The current library build configuration marks the core library target as proved while explicitly excluding provider, session, and process-spawn modules. That is not an end-to-end proof of the agent, its external effects, the model's output, or generated code.

## Evidence, not slogans

The AnTT gate is reproducible from a clean checkout. It fetches pinned public source revisions, builds the checker, runs the project specifications, exercises negative controls, and emits a machine-readable evidence record.

The last recorded gate lists **10 admitted declarations, 0 rejected declarations, and 0 holes** across the message, spawn, and tool-loop specifications. The negative controls for a type error and an unsolved hole are expected to be rejected.

Keep these evidence categories separate:

- AnTT declaration admission is evidence about the checked declarations.
- A Rattle compiler verdict applies to the configured modules and assumptions.
- A passing test shows that the tested case behaved as expected.
- None of these alone proves the entire runtime, operating system, provider, shell, generated program, or user's intent.

The package and REPL remain unproved. See [STRATEGY.md](STRATEGY.md), [ROADMAP.md](ROADMAP.md), and [rattle.toml](rattle.toml) for the exact scope.

## Quick start

### Requirements

- Linux
- Git and Bash
- Rust toolchain managed by `rustup`
- Bazel for building the REPL

### Reproduce the AnTT checks

From a fresh clone:

```sh
git clone https://github.com/Zdgsd/OpenRattle.git
cd OpenRattle

bash tools/setup-rattle-source.sh

(
  cd "$HOME/.cache/rattle-agent-src/rattle/antt"
  cargo build --release -p antt
)

ANTTPATH="$HOME/.cache/rattle-agent-src/rattle/antt/target/release/antt" \
  bash tools/check-specs.sh
```

The setup script pins the Rattle and rattle-json revisions used by the repository. The checker gate fails on missing tools, failed checks, unexpected rejected declarations, unexpected holes, or invalid evidence output. It also checks that intentionally invalid negative controls are rejected.

### Build the terminal prototype

After the dependency setup above:

```sh
bazel build //:repl
```

Configure an OpenAI-compatible chat-completions endpoint:

```sh
export OPENRATTLE_URL="http://127.0.0.1:8080/v1/chat/completions"
export OPENRATTLE_MODEL="your-model"
export OPENRATTLE_KEY="your-key"
bazel run //:repl
```

Optional settings:

- `OPENRATTLE_SYSTEM`: system prompt.
- `OPENRATTLE_BUDGET`: maximum tool-turn budget; defaults to 24.

The current CLI is a REPL, not a complete terminal UI. Provider behavior and tool protocol handling are early-stage.

## Security boundary

**Do not use this prototype with untrusted tasks or sensitive workspaces.**

The current `run` tool executes through `sh` with the permissions of the OpenRattle process. There is no complete operating-system sandbox, workspace confinement, or human approval gate. A formally specified dispatcher is not a sandbox.

Do not expose secrets in the process environment or point the agent at a production repository. Permission design, filesystem confinement, structured process execution, approval binding, cancellation, and output limits remain roadmap work.

## Architecture

```text
User task
   |
   v
Model / provider boundary
   |
   v
Message parsing and normalization
   |
   v
Rattle control layer
  - tool lookup
  - call identity and lifecycle
  - result matching
  - budgets and stop conditions
   |
   v
External execution boundary
  - shell / process
  - filesystem
   |
   v
Tool results back to model
```

The deterministic control layer is the first target for explicit contracts and machine-checkable obligations. Network, OS, shell, filesystem, provider, model, and generated-source behavior remain distinct trust boundaries.

## Roadmap

The work is staged:

1. Keep the AnTT checking pipeline reproducible and fail-closed.
2. Complete the tool-call state machine specification, implementation links, and negative controls.
3. Add a default-deny permission and execution boundary before expanding shell capabilities.
4. Build repository editing and review workflows on those foundations.
5. Harden provider behavior and evaluate end-to-end outcomes against a defined baseline.

See [ROADMAP.md](ROADMAP.md) for acceptance gates and [open issues](https://github.com/Zdgsd/OpenRattle/issues) for current work.

## Contributing

Contributions are welcome in Rattle implementation, AnTT models, tests, negative controls, threat analysis, reproducibility, and documentation.

Start with:

- [CONTRIBUTING.md](CONTRIBUTING.md)
- [AGENTS.md](AGENTS.md)
- [STRATEGY.md](STRATEGY.md)
- [ROADMAP.md](ROADMAP.md)

Small changes with explicit evidence are preferred. Never weaken a contract merely to make a checker pass. Report exactly what was checked and what remains unproved.

## Project identity

This repository is the independent **OpenRattle Agent** experiment at [Zdgsd/OpenRattle](https://github.com/Zdgsd/OpenRattle). It is not the [Open Rattle community language fork](https://github.com/openrattleorg/rattle), is not an official OpenCode port, and is not affiliated with or endorsed by Anthropic or OpenCode.

The project is listed in the [made with Rattle ecosystem directory](https://madewithrattle.com/p/zdgsd-openrattle).

## License

Apache-2.0. See [LICENSE](LICENSE).
