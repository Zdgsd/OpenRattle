# Agent instructions

Read README.md and STRATEGY.md before changing code or specifications.

## Project status

This is an independent, OpenCode-inspired Rattle experiment. It is not affiliated with or endorsed by OpenCode or Anthropic.

The package remains unproved:
- BUILD.bazel and rattle.toml deliberately keep proved = false.
- src/lib.rt exports only the message module.
- src/spawn.rt is an unintegrated, partial, unconfined Linux FFI prototype.
- specs/message.antt, specs/tool-loop.antt and specs/spawn.antt contain AnTT declarations that have been checked. Checker admission does not prove the Rattle implementation correct or establish that the specifications capture the intended behavior.
- specs/tool-loop.antt currently checks tool-name membership only. It is not a runtime tool-call state machine.

Do not change the package to proved = true or describe the agent as fully verified unless the implementation, specification correspondence and all required proof obligations have actually been checked.

## Working rules

1. Keep the core tool loop pure. Model registration, authorization, dispatch, call IDs, matching results, duplicate completion and iteration budgets before adding more process or provider code.
2. Keep external effects behind explicit interfaces. Mark foreign calls and assumptions clearly.
3. When changing an AnTT file, run rattle-pm check if the AnTT checker and package-manager prototype are available. Preserve the complete output and distinguish admitted declarations, rejected declarations, holes and process exit status.
4. A successful check with --allow-holes is not proof completion.
5. rattle-pm proof-status reads manifest metadata. It is not a live verification command and is not a signed attestation.
6. Do not weaken a specification just to make a check pass. Add negative cases that would fail if a key invariant were removed.
7. Update README.md and STRATEGY.md when the implementation status changes.

## First contribution

Start with [issue #1](https://github.com/Zdgsd/rattle-agent/issues/1): design and specify the pure tool-call state machine. A state-transition table and edge-case list are useful before implementation. For reproducible checker setup, see [issue #2](https://github.com/Zdgsd/rattle-agent/issues/2).
