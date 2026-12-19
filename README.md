# rattle-agent

**opencode — the open source coding agent, 234k stars — ported to Rattle, module by
module, and verified.**

This is the agent: the message layer, the tool loop, the provider calls, the TUI. In
Rattle, the language where every module carries a verdict. The TUI ships unproved. The
tool loop ships proved. *Fully verified* means every module has a verdict, not that every
module is proved — and the verdicts are the display:

```console
$ rattle-pm proof-status

PACKAGE       VERDICT    PROVED                OPEN
message       ◌ partial  twin checked          text_of proof
tool-loop     ✗ unproved —                     dispatch, loop measure
provider      ✗ unproved —                     HTTP, streaming
tui           ✗ unproved —                     (may stay unproved forever)
```

A port is never big-bang. It climbs four rungs — FFI shim, dialect port, contracts, full
proofs — module by module. The plan is [STRATEGY.md](STRATEGY.md).

## Status

Rung 1: the message layer is ported — `Role`, `Part`, `Message` and `text_of`, pure data
with no sockets and no processes. And the contract checks: `specs/message.antt` is the
twin, an AnTT declaration of the same contract, and the prebuilt checker admits it
against the monorepo's own libraries:

```console
$ rattle-pm check
rattle-pm: ✓ specs/message.antt — 1 admitted, 0 rejected, 0 holes; 259/259 modules whole (12107 kernel items)
rattle-pm: ✓ specs/tool-loop.antt — 3 admitted, 0 rejected, 0 holes; 259/259 modules whole (12107 kernel items)
rattle-pm: receipt recorded in rattle.toml
```

Two twins checked by the prebuilt antt before their `.rt` code lands — the message layer
(`text_of`) and the tool loop's dispatch step (`dispatched`/`dispatches`: every tool call the
model makes reaches a tool in the table). `rattle-pm check` is the verifier: it runs the
checker, records the receipts in `rattle.toml`, and exits 1 on any rejection so CI can gate
on it. The library gaps an agent hits first (process spawn, HTTP) are queued in STRATEGY.md.

## Part of the Rattle ecosystem

- [rattle-pm](https://github.com/Zdgsd/rattle-pm) — the package manager; `proof-status`
  renders the verdict table above.
- [rattle-json](https://github.com/Zdgsd/rattle-json) — the JSON module, the first real
  package (rung 1).
- [rattle-doctor](https://github.com/Zdgsd/rattle-doctor) — the toolchain harness.