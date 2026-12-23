<p align="center">
  <img src="assets/branding/openrattle-icon.svg" alt="OpenRattle Agent control-flow R mark" width="112">
</p>

<h1 align="center">OpenRattle Agent</h1>

<p align="center"><strong>A coding agent built with Rattle.</strong></p>

<p align="center">The model proposes tool calls. A Rattle state machine owns the control loop that accepts, tracks, and completes them.</p>

<p align="center">
  <a href="https://github.com/Zdgsd/OpenRattle/actions/workflows/specs.yml"><img src="https://github.com/Zdgsd/OpenRattle/actions/workflows/specs.yml/badge.svg?branch=main" alt="AnTT specs"></a>
  <a href="https://github.com/Zdgsd/OpenRattle/blob/main/LICENSE"><img src="https://img.shields.io/github/license/Zdgsd/OpenRattle" alt="Apache 2.0 license"></a>
  <a href="https://github.com/Zdgsd/OpenRattle/stargazers"><img src="https://img.shields.io/github/stars/Zdgsd/OpenRattle?style=flat" alt="GitHub stars"></a>
</p>

---

Most coding agents treat tool execution as glue around a model. OpenRattle takes a different route: the agent's tool-call control logic is written in **Rattle**, with selected invariants expressed in **AnTT**.

The model still writes code and proposes actions. OpenRattle is an experiment in making the program between those proposals and external effects explicit, deterministic, and checkable.

**The question:** how much of a coding agent's tool loop can be governed by contracts instead of prompt instructions?

This is independent research. It is not an official Anthropic, Rattle, or OpenCode project.

## The idea

~~~mermaid
flowchart LR
    U[Task] --> M[Model]
    M --> P[Provider and parser]
    P --> R["Rattle tool-loop state machine"]
    R -->|accepted call| X[External tool runner]
    R -->|refused call| N[Reject / stop]
    X --> O[Tool result]
    O --> P
~~~

The model is responsible for proposing actions. The control plane is responsible for the deterministic parts of the interaction:

- Tool-name lookup and dispatch.
- Empty and duplicate call-ID rejection.
- Tracking outstanding calls.
- Matching a result to the call it completes.
- Enforcing the configured tool-turn budget.

Those boundaries matter because model output is input. A malformed response, unknown tool, repeated identifier, stale result, or exhausted budget should have an explicit outcome rather than becoming ambiguous runtime state.

## What is implemented

The current terminal prototype can connect to an OpenAI-compatible chat-completions endpoint, parse tool requests, run the registered tools, return results to the model, and continue the conversation.

| Component | Current state | Boundary |
|---|---|---|
| Message model | Implemented | Message roles, parts, and text extraction in Rattle. |
| Tool loop | Implemented | Pure dispatch, pending-call lifecycle, and budget state in Rattle. |
| Tool-loop proofs | Selected obligations discharged | The configured proof-enabled library target covers the message and tool-loop modules. |
| AnTT specifications | CI-checked | The latest recorded gate admitted 14 declarations, with 0 rejected and 0 holes across three spec files. This checks the specification world, not the entire implementation. |
| Provider | Prototype | HTTP and model-response parsing remain an unproved boundary. |
| Process runner | Prototype | Linux process FFI; not a sandbox. |
| Session and REPL | Runnable prototype | Connects provider, state machine, and runner. The terminal interface is a REPL, not a full TUI. |
| Whole package | **Unproved** | The package manifest and REPL binary remain configured as unproved. |

The clean-checkout AnTT workflow is in CI. It fetches pinned Rattle source, builds the checker, runs the specifications and negative control, and uploads an evidence record.

## What is not claimed

A passing proof obligation does not make the model correct. A checked specification does not automatically prove that the implementation refines it. A deterministic tool loop does not make external commands safe.

The project does **not** currently claim:

- that the whole agent or REPL is formally verified;
- that model-generated code is correct;
- that the process runner is isolated;
- that the agent is safe for untrusted repositories;
- that it reduces coding errors or beats another agent on a validated benchmark.

The package manifest keeps <code>proved = false</code>. The REPL binary is configured unproved. The provider, session, and process-execution modules are outside the library proof set.

## Security warning

The default tools are deliberately small:

- <code>read</code> reads a file using <code>cat</code>.
- <code>run</code> executes a command through <code>sh -c</code> with the permissions of the user running OpenRattle.

There is no complete OS sandbox, workspace confinement, or human approval gate yet. Do not run this against sensitive repositories, expose secrets in its environment, or give it untrusted tasks. Use a disposable test workspace.

## Run the prototype

Requirements: Git, Bazel, and an OpenAI-compatible chat-completions endpoint. A local llama-server or another compatible provider can be used.

~~~sh
git clone https://github.com/Zdgsd/OpenRattle.git
cd OpenRattle

# Fetch the pinned Rattle and rattle-json sources and apply the AnTT wiring.
bash tools/setup-rattle-source.sh

# Build the terminal REPL.
bazel build //:repl
~~~

Configure the endpoint and model:

~~~sh
export OPENRATTLE_URL="http://127.0.0.1:8080/v1/chat/completions"
export OPENRATTLE_MODEL="your-model"
export OPENRATTLE_KEY="your-key"

bazel run //:repl
~~~

Optional settings:

| Variable | Purpose |
|---|---|
| <code>OPENRATTLE_SYSTEM</code> | System prompt. |
| <code>OPENRATTLE_BUDGET</code> | Maximum tool-turn budget; defaults to 24. |

The setup script pins the Rattle and rattle-json source revisions. It places the dependency checkouts beside the repository in the layout expected by the current Bazel overrides.

## Where to look

- [Tool-loop transition table](docs/TOOL-LOOP-TRANSITIONS.md) — accepted and refused transitions, contracts, proof obligations, and negative tests.
- [Strategy](STRATEGY.md) — architecture and verification boundaries.
- [Roadmap](ROADMAP.md) — staged work and acceptance gates.
- [Contributing](CONTRIBUTING.md) — contributor workflow and pull-request rules.
- [Agent instructions](AGENTS.md) — repository-specific instructions for coding agents.
- [Open issues](https://github.com/Zdgsd/OpenRattle/issues) — current work and review opportunities.
- [AnTT workflow](https://github.com/Zdgsd/OpenRattle/actions/workflows/specs.yml) — clean-checkout specification gate.

## What comes next

1. Extend the implementation-to-specification connection without expanding proof claims beyond the checked boundary.
2. Add explicit authorization, approval, and execution isolation before broadening the tool surface.
3. Improve the provider protocol and terminal interaction.
4. Publish benchmark runs with task definitions, scripts, raw traces, model identity, and reproducible instructions before making performance claims.
5. Build repository editing and review workflows on top of those foundations.

## Contributing

Contributions are useful in Rattle implementation, AnTT specifications, negative tests, provider boundaries, execution security, and documentation. Start with an issue or a small change that can be tested independently.

Every contribution should state what was run, what passed, and what remains unverified. Do not weaken a contract merely to make a checker pass.

## License

Apache-2.0. See [LICENSE](LICENSE).
