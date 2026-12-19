# Contributing

This is an early research project. The most useful contributions improve the design of the tool-call state machine or make the proof status easier to inspect.

## Start here

Read:
- [README](README.md) for the actual implementation and proof scope.
- [STRATEGY](STRATEGY.md) for the module plan and trust boundaries.
- [Issue #1](https://github.com/Zdgsd/rattle-agent/issues/1) for the first state-machine task.

## Good first contributions

- Write a state-transition table for assistant turns, tool calls, authorization, results and termination.
- Review the proposed invariants and identify missing edge cases.
- Make the local AnTT project reproducible from a clean CI checkout ([issue #2](https://github.com/Zdgsd/rattle-agent/issues/2)).
- Add tests for unknown tools, denied calls, duplicate call IDs, mismatched results, missing results and budget exhaustion.
- Propose AnTT specifications for one invariant at a time.
- Improve the explanation of which code and assumptions a checked declaration actually covers.

## Proof and status rules

- Keep the package marked unproved until the implementation-to-specification relationship and all required obligations are established.
- Do not describe an admitted AnTT declaration as proof that the Rattle source implementation is correct.
- Report open goals and checker exit status. A run with --allow-holes may succeed while goals remain open.
- The proof-status command reports declared manifest metadata; it does not independently verify dependencies or provide a signed provenance attestation.
- Keep FFI, process, network and terminal assumptions visible.

## Pull requests

Keep changes focused. Include:
1. The claim or behavior being changed.
2. The relevant source, spec and tests.
3. The exact checker command and output, if run.
4. Any remaining holes, axioms or unverified boundaries.

This repository is an independent community experiment. It is not an official OpenCode port or an Anthropic-maintained project.
