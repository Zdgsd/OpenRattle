<p align="center">
  <img src="assets/branding/openrattle-icon.svg" alt="OpenRattle symbol: a rounded R ribbon with a terminal chevron and rattle marks" width="156">
</p>

<h1 align="center">OpenRattle</h1>

<p align="center"><strong>Plan. Code. Verify.</strong></p>

<p align="center">An independent coding-agent research project built with Rattle.</p>

OpenRattle is an early, independent coding-agent experiment. A model receives a task, asks for tools, and gets their results back in the conversation. The difference we want to explore is where Rattle and AnTT can help: the control plane that decides which tool calls are valid, how results are matched, when execution stops, and which changes may proceed.

The research question:

> Can a coding agent reduce avoidable failures by putting explicit, machine-checkable rules around its own tool execution?

That is a hypothesis to test, not a performance claim. AnTT does not make an LLM's suggestions correct, and this repository is not fully verified.

OpenRattle is inspired by the workflow and module boundaries of [OpenCode](https://github.com/anomalyco/opencode). It is not an OpenCode port and is not affiliated with or endorsed by OpenCode's maintainers. It is also independent of the [Open Rattle community fork](https://github.com/openrattleorg/rattle), and is not affiliated with or endorsed by Anthropic.

## Current state

**Research prototype — not for production or untrusted workspaces.**

The current terminal REPL can talk to an OpenAI-compatible chat-completions endpoint, process model tool requests, run a shell command, read a file, return tool output and continue the conversation. The repository records a successful smoke test against a local llama-server.

| Area | Current state | What that means |
|---|---|---|
| Message model | Implemented | Role, Part, Message and text extraction exist in src/message.rt. |
| Tool loop | Implemented; dispatch and identity proofs discharged | Pure dispatch and pending-call state exist in src/tool_loop.rt. The crate's proof pass discharges the tool-loop and message obligations (BUILD.bazel proved = True for those modules); the boundary modules stay unproved. |
| Process execution | Prototype | src/spawn.rt uses Linux process FFI. It is an external, unconfined boundary. |
| Provider | Prototype | src/provider.rt handles the current HTTP/model protocol. Streaming and provider hardening remain future work. |
| Session and REPL | Runnable prototype | src/session.rt connects the provider, tool loop and process runner; src/main.rt exposes a terminal REPL. |
| AnTT files | Checker-admitted declarations | The latest recorded check lists 10 declarations admitted, 0 rejected and 0 holes across the three AnTT files. This is not an implementation-level proof of the whole agent. |
| Whole package | **Unproved** | rattle.toml keeps proved = false; the REPL binary is also configured unproved. Some library modules are explicitly excluded from proof in BUILD.bazel. |

The current default tools are:

- read: reads a file using cat.
- run: executes a command through sh.

**Security warning:** run is shell execution under the permissions of the user running OpenRattle. There is no complete operating-system sandbox, workspace confinement or human approval gate yet. Do not point it at a sensitive repository, expose secrets in its environment, or use it with untrusted tasks.

## Why Rattle and AnTT?

A normal coding agent asks a model what to do and then interprets its response. The model can be wrong, return malformed tool calls, repeat a call, mismatch a result, or keep asking for work after its budget should have ended.

Rattle gives us a way to state properties of program behavior as contracts. AnTT checks mathematical declarations and proofs. That makes the agent's deterministic control logic a promising place to apply formal methods.

The tool loop should enforce properties such as:

1. An unknown tool name never becomes an executable command.
2. A tool result can only complete the outstanding call with the same identifier.
3. A call cannot be completed twice.
4. Duplicate call identifiers are rejected rather than made ambiguous.
5. The agent cannot exceed its configured execution budget, including when a model returns a batch of calls.
6. A denied or unapproved action never reaches the process runner.

These rules can make the control plane more dependable. They do not prove that the model's proposed code is useful, that a task specification captures the user's intent, or that external programs are safe.

## Architecture

~~~text
             User task
                 |
                 v
        Model / provider boundary
                 |
                 v
        Message parsing and normalization
                 |
                 v
       Pure tool-call state machine
       - lookup and authorization
       - call identity and lifecycle
       - result matching
       - budgets and stop conditions
                 |
                 v
         Permission / approval gate
                 |
                 v
          External tool runner
       shell, filesystem, processes
                 |
                 v
          Results back to model
~~~

The state machine and policy decisions are the first targets for contracts and proofs. Model APIs, the operating system, the shell, filesystem effects and generated source remain external or separately trusted boundaries unless and until they receive their own treatment.

## Try the current prototype

The build currently uses local Bazel overrides in MODULE.bazel. `tools/setup-rattle-source.sh` creates the sibling layout a fresh clone needs: it clones `anthropics/rattle` at the pinned commit, fetches `rattle-json`, applies the vendored AnTT wiring, and places the siblings where the relative mounts resolve:

- Rattle: ../rattle-src/rattle
- rattle-json: ../rattle-json

The clean-checkout CI workflow is in [PR #5](https://github.com/Zdgsd/OpenRattle/pull/5): the specs job builds AnTT from the pinned source and runs the same gate from a fresh clone.

In a workspace with those dependencies present:

~~~sh
bazel build //:repl
~~~

Configure an OpenAI-compatible endpoint and model, then run:

~~~sh
export OPENRATTLE_URL="http://127.0.0.1:8080/v1/chat/completions"
export OPENRATTLE_MODEL="your-model"
export OPENRATTLE_KEY="your-key"
bazel run //:repl
~~~

Optional settings:

- OPENRATTLE_SYSTEM: system prompt.
- OPENRATTLE_BUDGET: maximum tool-turn budget; defaults to 24.

The current CLI is a REPL, not a full terminal UI. Its tool protocol and quoting behavior are early-stage. Do not treat a successful smoke test as a security review.

## Roadmap

The project roadmap is in [ROADMAP.md](ROADMAP.md). The immediate work is:

1. Prove the `completes` membership and uniqueness obligations (Priority 1; the transition table names the open row).
2. Re-run the bazel proof pass and the negative tests on the current branch — the test target changed after its last recorded run.
3. Add explicit permission, approval and execution boundaries before expanding the tool surface.
4. Build repository editing and review workflows on top of those foundations.

The project will not claim a lower coding error rate until a repeatable evaluation compares OpenRattle with a defined baseline on the same tasks.

## Contributing

Contributions are welcome in code, specifications, tests, design review and documentation. Start with:

- [CONTRIBUTING.md](CONTRIBUTING.md) — contributor workflow and pull-request rules.
- [AGENTS.md](AGENTS.md) — instructions for coding agents working in this repository.
- [STRATEGY.md](STRATEGY.md) — architecture and verification boundaries.
- [ROADMAP.md](ROADMAP.md) — staged goals and acceptance gates.
- [Open issues](https://github.com/Zdgsd/OpenRattle/issues).

Small, testable changes are preferred. State exactly what was checked and what remains unchecked. Never weaken a contract merely to make a checker pass.

## License

Apache-2.0. See [LICENSE](LICENSE).
