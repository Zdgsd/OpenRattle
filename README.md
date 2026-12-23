<p align="center">
  <img src="assets/branding/openrattle-icon.svg" width="112" alt="OpenRattle mechanical R icon">
</p>

<h1 align="center">OpenRattle</h1>

<p align="center"><strong>MODEL OUTPUT IS NOT CONTROL FLOW.</strong></p>

<p align="center">A coding agent built with Rattle.<br>
The model proposes actions. A deterministic Rattle state machine controls the tool loop.</p>

<p align="center">
  <a href="https://github.com/Zdgsd/OpenRattle/actions/workflows/specs.yml"><img src="https://github.com/Zdgsd/OpenRattle/actions/workflows/specs.yml/badge.svg?branch=main" alt="AnTT specifications CI"></a>
  <a href="https://github.com/Zdgsd/OpenRattle/blob/main/LICENSE"><img src="https://img.shields.io/github/license/Zdgsd/OpenRattle" alt="Apache-2.0 license"></a>
</p>

<p align="center">
  <img src="assets/branding/control-path.svg" alt="OpenRattle control path: model, provider, Rattle state machine, external tool runner" width="100%">
</p>

---

Most coding agents rely on application code and prompts to manage the space between a model's response and an external action.

**OpenRattle puts that control loop in Rattle.**

The model proposes tool calls. The Rattle state machine handles tool lookup, call identity, pending results, and the configured execution budget. Selected properties are expressed in AnTT and checked separately from the implementation.

This is an independent research prototype—not an official Anthropic, Rattle, or OpenCode project.

## What the control plane does

| Responsibility | Rule |
|---|---|
| Dispatch | Only registered tool names resolve to executable programs. |
| Call identity | Empty and duplicate IDs are refused. |
| Result matching | A result completes only a matching pending call. |
| Lifecycle | A completed call cannot complete again. |
| Budget | A tool call cannot be accepted after the configured budget is spent. |

The model can still propose bad code, misunderstand a task, or return malformed output. The purpose of the control plane is narrower: make the program's own tool-call transitions explicit and testable.

## Current state

<kbd>Research prototype</kbd> <kbd>Linux</kbd> <kbd>OpenAI-compatible endpoint</kbd>

| Part | Status |
|---|---|
| Message model and tool loop | Implemented in Rattle. |
| Selected Rattle contracts | Discharged for the message and tool-loop modules in the proof-enabled library target. |
| AnTT specifications | Latest recorded gate: 14 admitted declarations, 0 rejected, 0 holes across three spec files. |
| Clean-checkout CI | Fetches pinned Rattle source, builds the checker, runs specs and a negative control, and uploads evidence. |
| Provider, session, process runner | Prototype boundaries; excluded from the library proof set. |
| Whole package and REPL | Unproved. |

An AnTT declaration being admitted is not the same as proving the implementation refines it. A proof-enabled library target is not a proof of the whole agent. The package manifest remains <code>proved = false</code>; the REPL binary is also configured unproved.

## Run it

The current interface is a terminal REPL. It connects to an OpenAI-compatible chat-completions endpoint.

**Requirements:** Git, Bazel, and a compatible endpoint. The commands below fetch the pinned Rattle and rattle-json sources before building.

~~~sh
git clone https://github.com/Zdgsd/OpenRattle.git
cd OpenRattle

bash tools/setup-rattle-source.sh
bazel build //:repl
~~~

Configure the model endpoint:

~~~sh
export OPENRATTLE_URL="http://127.0.0.1:8080/v1/chat/completions"
export OPENRATTLE_MODEL="your-model"
export OPENRATTLE_KEY="your-key"

bazel run //:repl
~~~

Optional environment variables:

| Variable | Purpose |
|---|---|
| <code>OPENRATTLE_SYSTEM</code> | System prompt. |
| <code>OPENRATTLE_BUDGET</code> | Maximum tool-turn budget; defaults to 24. |

## Security boundary

<blockquote>
<strong>Do not run this against sensitive or untrusted workspaces.</strong>

The default <code>read</code> tool reads files using <code>cat</code>. The default <code>run</code> tool executes commands through <code>sh -c</code> with the permissions of the user running OpenRattle. There is no complete OS sandbox, workspace confinement, or human approval gate yet. Use a disposable test repository and keep secrets out of the process environment.
</blockquote>

Rattle contracts govern the control logic that is actually in scope. They do not make shell commands safe, validate model intent, or prove generated code correct.

## Explore the repository

- [Tool-loop transition table](docs/TOOL-LOOP-TRANSITIONS.md) — transitions, contracts, proof obligations, and negative tests.
- [Strategy](STRATEGY.md) — architecture and verification boundaries.
- [Roadmap](ROADMAP.md) — staged work and acceptance gates.
- [Contributing](CONTRIBUTING.md) — contributor workflow.
- [Agent instructions](AGENTS.md) — guidance for coding agents working in this repository.
- [AnTT CI workflow](https://github.com/Zdgsd/OpenRattle/actions/workflows/specs.yml) — checker run and evidence artifact.
- [Open issues](https://github.com/Zdgsd/OpenRattle/issues) — current work.

## Direction

The next milestones are explicit authorization and approval, stronger isolation around process execution, better provider handling, and benchmark runs that include task definitions, raw records, exact model identity, and reproduction steps.

Performance and reliability claims will be made only when the experiment can be rerun from the repository.

## Contributing

Rattle implementation, AnTT specifications, negative tests, provider boundaries, execution security, and documentation all need review. Keep changes small, state exactly what was tested, and do not weaken a contract to make a checker pass.

## License

Apache-2.0. See [LICENSE](LICENSE).
