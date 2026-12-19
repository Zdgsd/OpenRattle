# rattle-agent — the port plan

The fully verified AI agent. A port of opencode (the open source coding agent, 234k
stars) into Rattle, climbing the four-rung ladder module by module. *Fully verified*
means every module has a verdict, not that every module is proved.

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

A framework climbs rung by rung **module by module**: its TUI ships unproved, its tool
loop ships proved. Each rung is roughly one session of work per module.

## What the agent needs first (the library gaps)

The standard library lacks what an agent runs on. Port in this order:

| Need           | Rung | Why                                                                    |
|----------------|------|------------------------------------------------------------------------|
| JSON parse/emit| 2    | Small and pure; every provider-API call passes through it. **Done: rattle-json.** |
| Process spawn  | 1    | The tool loop runs tools as processes; `library/std` cannot spawn today |
| HTTP client    | 1→2  | Needs sockets; `os::linux` has no `mmap` or `io_uring` yet             |
| TTY / raw mode | 0–1  | The TUI may stay unproved forever                                      |

## The verdicts are the display

`rattle-pm proof-status` on this repo renders the table: every module's verdict, with its
receipts (what is proved, what is open, which axioms). That is the marketing — a 234k-star
agent whose every module carries a verdict, and the verdicts are the display.

## Session plan

1. **Now** — message layer (rung 1→2): ported, contracts written, proofs open.
2. Process spawn (rung 1) — the tool loop's foundation; the library gap that blocks everything.
3. tool-loop (rung 1→2) — dispatch + the loop termination measure.
4. provider (rung 1→2) — HTTP, streaming.
5. tui (rung 0–1) — ships unproved, on purpose.