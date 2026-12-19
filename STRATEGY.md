# rattle-agent — the port plan

An independent experiment in building a coding agent in Rattle, inspired by the module
boundaries and workflow of [OpenCode](https://github.com/anomalyco/opencode). It is not
an official port and is not affiliated with or endorsed by the OpenCode maintainers.

The goal is to make proof status explicit module by module. A status label is not itself
a proof: this repository currently marks the package unproved, and the runtime tool loop
has not been implemented.

## The target

opencode's agent, taken from its real package structure:

| opencode package   | Rattle module | What it is                                            |
|--------------------|---------------|-------------------------------------------------------|
| `schema`/`protocol`| `message`     | Messages, parts, tool calls — the agent's vocabulary  |
| `ai`               | `provider`    | Provider API calls (HTTP, streaming)                  |
| `core`             | `tool-loop`   | The agent loop: dispatch tools, feed results back     |
| `tui`              | `tui`         | The terminal UI (may stay unproved forever)           |

## The four-rung ladder

| Rung             | What                                                                                     | Stop here when                                        |
|------------------|------------------------------------------------------------------------------------------|-------------------------------------------------------|
| 0. FFI shim      | Call the Rust crate as-is; contract is an axiom; `proved = False`                        | The crate is stable, large, or not worth porting      |
| 1. Dialect port  | Copy as `.rs`; compiles and runs today, unproved, with ordinary verdicts                 | You want it in Rattle now, with fast code             |
| 2. Contracts     | Rename to `.rt`, add `ensures`/`requires`; generated proofs cover safe code              | Behaviour matters beyond its tests                    |
| 3. Full proofs   | `specs/` + `proofs/`, invariants and lemmas; `proved = true`                             | It is core — anything a million runs pass through     |

The intended path is rung by rung, **module by module**. The pure tool-loop state machine
is a candidate for strong specifications and proofs; process, provider and TUI boundaries
may remain partly or entirely unproved. That is a target, not the current state.

## What the agent needs first (the library gaps)

The standard library lacks what an agent runs on. Port in this order:

| Need           | Rung | Why                                                                    |
|----------------|------|------------------------------------------------------------------------|
| JSON parse/emit| 2    | Small and pure; every provider-API call passes through it. **Done: rattle-json.** |
| Process spawn  | 1    | The tool loop runs tools as processes; `library/std` cannot spawn today |
| HTTP client    | 1→2  | Needs sockets; `os::linux` has no `mmap` or `io_uring` yet             |
| TTY / raw mode | 0–1  | The TUI may stay unproved forever                                      |

## Proof status

`rattle-pm proof-status` currently reads the declarations in `rattle.toml`; it does not
re-run AnTT or independently certify dependencies. `rattle-pm check` runs the checker
over the local AnTT files and records a receipt. Those checks do not prove that the
corresponding runtime implementation is correct.

Keep the package marked unproved until the actual obligations are discharged and the
implementation-to-specification relationship is established.

## Session plan

1. **Message model** — `Role`, `Part`, `Message` and `text_of`; AnTT declarations are checked, but the package remains unproved. Done.
2. **Process-spawn prototype** — `src/spawn.rt` sketches Linux `fork`/`execvp`/`waitpid` behind an explicit `partial`/`unconfined` boundary. Done, and now used by the runtime.
3. **Tool loop** — the pure state machine with call/result invariants and bounded termination, `src/tool-loop.rt`. Done.
4. **Provider + runtime + REPL** — `src/provider.rt` (HTTP, rung 1), `src/session.rt` (`user_turn`), and the `repl` binary. Done, verified against a live local model.
5. **Proof pass, rung 2→3** — the tool loop's four invariants are stated in `specs/tool-loop.antt` but not yet proved of the Rattle code. This is the next rung.
6. **tui (rung 0–1)** — optional terminal interface; it may remain unproved.