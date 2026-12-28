# Architecture and verification strategy

OpenRattle is a coding-agent experiment built with Rattle. This document describes the architecture and the rules used to decide what can be claimed about it. For ordered work and acceptance gates, see [ROADMAP.md](ROADMAP.md).

## Product thesis

Model output is probabilistic. The program that interprets and executes that output does not have to be equally ambiguous.

OpenRattle puts a pure control layer between the model and external effects. That layer should decide which tools exist, whether calls are valid and authorized, which result belongs to which call, and when work must stop. Rattle contracts and AnTT proofs are candidates for making those decisions explicit and checkable.

The expected benefit is narrower than "AI code is correct": reduce failures caused by agent orchestration and control logic. Whether this improves end-to-end coding outcomes is an empirical question.

The [workspace agent](docs/WORKSPACE.md) captures the first dispatch difference per live batch. The same [offline decision replay](benchmark/REPLAY.md) format carries batch boundaries, local ID numbers and registration bits. A reviewer can check the first policy disagreement, the budgets that preserve it, and a contrasting input on which both policies agree. [Research criteria](docs/RESEARCH.md) separate the value of sharing evidence from the performance effect of changing runtime rules.

## System shape

~~~text
Provider HTTP
    |
    v
Message parsing and normalization
    |
    v
Pure control state machine
    |
    v
Permission and approval policy
    |
    v
External executor
    |
    v
Result validation and state transition
    |
    +------> Provider
~~~

The provider and executor are effectful boundaries. The state machine should remain pure so its behavior can be reasoned about independently.

## Current modules

| Module | Responsibility | Current boundary |
|---|---|---|
| src/message.rt | Message roles, parts and text extraction | Rattle implementation; an AnTT twin exists and is checker-admitted. |
| src/tool_loop.rt | Tool lookup, dispatch, pending call IDs, completion, budget counter | [Normal-return correspondence](docs/TOOL-LOOP-TRANSITIONS.md#admission-and-dispatch) for registration, admission and completion. [Finite histories](docs/TOOL-LOOP-TRANSITIONS.md#history-preservation) of these contracts preserve unique nonempty pending IDs, the registry and the budget bound. |
| src/spawn.rt | Linux child process execution and wait-status handling | FFI / OS boundary; prototype, not a sandbox. |
| src/provider.rt | HTTP request and provider response parsing | Network and protocol boundary; prototype. |
| src/session.rt | Conversation loop connecting provider, state machine and process runner | Runtime orchestration; unproved boundary. |
| src/main.rt | Research REPL and environment configuration | Pilot entry point; binary configured unproved. |
| src/gate.rt | Batch, review and read-streak decisions for the workspace agent | Unproved worker that calls the shared Rattle library without tool effects. |
| openrattle_cli/ | Terminal, structured provider, project memory, review, file operations and optional isolated test recipe | Unproved Python boundary. Its live and saved proposals use the native gate. |

The research REPL offers run and read. Its run invokes sh -c and can execute arbitrary commands with the permissions of the process. The workspace agent offers list, read, search, edit and test; an admitted call still requires argument validation and applicable approvals. Both workspace interfaces use the same session. Direct providers and the optional local Astra adapter supply model replies only. Each workflow has a separate effect boundary.

## Verification levels

Use these terms precisely. They describe different evidence and are not interchangeable.

| Level | Meaning | What it does not mean |
|---|---|---|
| Source exists | The module is present in the repository. | It compiles or behaves correctly. |
| Compiles / runs | The relevant build or smoke test succeeded. | The behavior is formally established. |
| Tests pass | The stated tests pass for the tested inputs. | All inputs or schedules are covered. |
| AnTT declarations admitted | AnTT accepted the listed declarations in the checked files. | The Rattle implementation satisfies them or that they express the user's intent. |
| Rattle verdict | The compiler's configured proof obligations passed for the target being built, under the compiler's documented trusted base and exclusions. | Every module, binary, dependency, provider or OS effect is covered. |
| Independently reproduced | Another clean environment reran the same checks against pinned inputs. | The checker, compiler, specification or environment is infallible. |

The repository records 17 admitted AnTT declarations across message.antt, spawn.antt and tool-loop.antt, with no rejected declarations or holes in that run. Declarations include definitions. The separate replay model checks projected call sequences. Neither result establishes implementation-level correctness of the whole agent.

The top-level package manifest remains proved = false. The repl binary is configured unproved. BUILD.bazel also explicitly excludes provider, session and spawn from the library's proof set. Keep these boundaries visible.

## Core invariants to establish

The first target is the control state machine, not the model or terminal UI.

1. A tool is executable only if it is registered and authorized.
2. Call identifiers are non-empty and unique in the relevant outstanding-call scope.
3. A result can only complete its matching outstanding call.
4. A call can complete at most once.
5. A denied, unknown, malformed or stale call cannot reach the executor.
6. Budget limits are enforced before accepting and executing each call, including within a batch.
7. Every accepted transition preserves the state invariants.

These are targets. The controlled session currently checks registration, pending identity and a per-call budget. The checked library contracts leave independent authorization, batch orchestration, late results after ID reuse and external effects open. See [the evidence table](docs/TOOL-LOOP-TRANSITIONS.md) for the exact scope.

## Proof discipline

- Put the property in a contract or a specification before claiming it.
- Make the relationship between the Rattle implementation and AnTT model explicit. A separately admitted model does not automatically establish the implementation.
- Run negative controls: intentionally remove or weaken an invariant and confirm that the relevant test or proof fails.
- Record exact commands, tool versions, source revisions, output, holes, axioms and exclusions.
- A checker run with holes allowed is exploratory evidence, not proof completion.
- Never weaken a contract solely to get a green build.
- Keep proved = false until the package-level and binary-level claims are justified by the actual compiler verdict and documented scope.

## External trust boundaries

The model, provider API, response parser, process runner, shell, filesystem, Linux kernel, build system, compiler frontend and any foreign functions are not magically verified by the existence of AnTT files. Each boundary must be documented, constrained and tested.

A proof that a control function follows its contract does not establish that the contract captures the user's goal. A proof does not make a hostile shell command harmless. A successful model response does not authorize a tool call. These distinctions guide the roadmap.
