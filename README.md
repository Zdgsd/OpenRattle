<p align="center">
  <img src="assets/branding/openrattle-icon.svg" width="112" alt="OpenRattle mechanical R icon">
</p>

<h1 align="center">OpenRattle</h1>

<p align="center"><strong>Turn a coding agent’s tool decision into a reproducible test.</strong></p>

<p align="center">OpenRattle checks proposed calls in Rattle.<br>
Replay a decision offline and share the exact conditions that changed it.</p>

<p align="center">
  <a href="https://github.com/Zdgsd/OpenRattle/actions/workflows/specs.yml"><img src="https://github.com/Zdgsd/OpenRattle/actions/workflows/specs.yml/badge.svg?branch=main" alt="AnTT specifications CI"></a>
  <a href="https://github.com/Zdgsd/OpenRattle/blob/main/LICENSE"><img src="https://img.shields.io/github/license/Zdgsd/OpenRattle" alt="Apache-2.0 license"></a>
</p>

<p align="center">
  <img src="assets/branding/control-path.svg" alt="OpenRattle control path: model, provider, Rattle state machine, external tool runner" width="100%">
</p>

---

## Reproduce a duplicate call in 107 bytes

A model asked for two tools in one reply and used the same ID twice. Would the second call run? Would raising the budget change the answer? A reviewer can answer both questions without the original commands, repository or model.

From this checkout, with Python 3.10+ and no model or compiler:

```sh
python3 benchmark/replay.py --case conventional/mal-duplicate-id/1 --export > case.json
python3 benchmark/replay.py --witness case.json
```

```json
{"schema":"openrattle/dispatch-v1","budget":24,"steps":[[true,1,true],[false,1,true]],"reason":"duplicate"}
```

The two `1`s mean the IDs match. For **every budget of two or more**, the conventional policy dispatches the second call and the controlled policy refuses it. Later calls cannot change that first difference. Give the second call a fresh ID and the policies agree on both calls.

Already have an agent? [Import a saved Chat Completions response](benchmark/REPLAY.md#import-a-batch-from-another-agent) with `--response`. With the checker set up, add `--check-antt` to check the statements about the model. `--check-rattle KIT` runs the examples against the actual tool-loop module. [Replay guide and pilot results](benchmark/REPLAY.md) · [Research questions and release criteria](docs/RESEARCH.md).

OpenRattle is an independent research prototype. It has no official affiliation with Anthropic, Rattle or OpenCode.

## What the control plane does

| Responsibility | Rule |
|---|---|
| Dispatch | Only registered tool names resolve to executable programs. |
| Call identity | Empty IDs and IDs already pending are refused. Completed IDs can be used again. |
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
| AnTT specifications | 17 admitted declarations, 0 rejected, 0 holes across three spec files. The offline replay model is checked separately. |
| Clean-checkout CI | Fetches pinned Rattle source, builds the checker, runs specs and a negative control, and uploads evidence. |
| Provider, session, process runner | Prototype boundaries; excluded from the library proof set. |
| Whole package and REPL | Unproved. |

An AnTT declaration being admitted is not the same as proving the implementation refines it. A proof-enabled library target is not a proof of the whole agent. The package manifest remains <code>proved = false</code>; the REPL binary is also configured unproved.

## Run it

The current interface is a terminal REPL. It connects to an OpenAI-compatible chat-completions endpoint.

**Requirements:** Git, Bazel, a bootstrapped Rattle compiler and a compatible local endpoint. The setup script fetches sources. Follow the [upstream bootstrap instructions](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/README.md#building-from-source) if `../rattle-src/rattle/build/rattle` is missing. The offline example above needs none of this setup.

~~~sh
git clone https://github.com/Zdgsd/OpenRattle.git
cd OpenRattle

bash tools/setup-rattle-source.sh
bazel build //:repl
~~~

Configure the model endpoint:

~~~sh
export OPENRATTLE_URL="http://127.0.0.1:8080"
export OPENRATTLE_MODEL="your-model"
export OPENRATTLE_KEY="your-key"

bazel run //:repl
~~~

Optional environment variables:

| Variable | Purpose |
|---|---|
| <code>OPENRATTLE_SYSTEM</code> | System prompt. |
| <code>OPENRATTLE_BUDGET</code> | Maximum tool-turn budget; defaults to 24. |
| <code>OPENRATTLE_TRACE</code> | Append JSONL events. Use a fresh path and one user turn for replay. Raw files include tool names and call IDs. |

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

The next experiments ask which decisions can be reproduced across different agent runtimes, and how often those decisions prevent wasted work. The [published pilot](benchmark/REPLAY.md#what-the-pilot-shows) measures recorded usage. Its aggregate token difference does not establish a cost reduction for ordinary coding.

## Contributing

Rattle implementation, AnTT specifications, negative tests, provider boundaries, execution security, and documentation all need review. Keep changes small, state exactly what was tested, and do not weaken a contract to make a checker pass.

## License

Apache-2.0. See [LICENSE](LICENSE).
