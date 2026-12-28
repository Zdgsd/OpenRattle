<p align="center">
  <img src="assets/branding/openrattle-icon.svg" width="72" alt="OpenRattle mechanical R icon">
</p>

<h1 align="center">OpenRattle</h1>

<p align="center"><strong>A terminal coding agent that turns tool mistakes into regression tests.</strong></p>

<p align="center">Review each diff before it changes your files. Replay past tool decisions offline.</p>

<p align="center">
  <a href="https://github.com/Zdgsd/OpenRattle/actions/workflows/specs.yml"><img src="https://github.com/Zdgsd/OpenRattle/actions/workflows/specs.yml/badge.svg?branch=main" alt="AnTT specifications CI on main"></a>
  <a href="https://github.com/Zdgsd/OpenRattle/blob/main/LICENSE"><img src="https://img.shields.io/github/license/Zdgsd/OpenRattle" alt="Apache-2.0 license"></a>
</p>

<p align="center">
  <a href="#install-the-linux-preview">Install on Linux</a> ·
  <a href="#try-the-workspace-agent">Try the offline tour</a> ·
  <a href="docs/WORKSPACE.md">Workspace guide</a> ·
  <a href="docs/TERMINAL-CHECKS.md">Checks and limitations</a>
</p>

![OpenRattle’s wing beside a vertical divider and agent description, with the offline tour prompt below](assets/terminal/tour.png)

## Install the Linux preview

**Linux x86-64 with AVX2, glibc and Python 3.10+.** Use a UTF-8 terminal with `curses`. The source installer needs internet access and [build tools](docs/WORKSPACE.md#installation-and-upgrades). It checks pinned SHA-256 digests before running Bazel and the [unsigned community Rattle compiler](https://github.com/rattle-foundation/rattle/releases/tag/v0.1.0-preview.2). Proceed only if you trust those downloads.

Clone the repository, install for your user and start the tour. No `sudo`, pip packages or model account required.

```sh
git clone https://github.com/Zdgsd/OpenRattle.git &&
  ./OpenRattle/install.py &&
  "$HOME/.local/bin/openrattle" --tour
```

Already in the checkout? Run `./install.py`. It builds the native gate in a temporary directory and runs the demo before switching `~/.local/bin/openrattle` to the new build. If the command is missing from your shell, run `export PATH="$HOME/.local/bin:$PATH"`. [Upgrades and rollback](docs/WORKSPACE.md#installation-and-upgrades).

<details>
<summary>Build prerequisites and offline installation</summary>

The source installer looks for Git, curl, Bash, GCC/G++, make, patch, unzip and `ld.gold` in `/usr/bin` or `/bin`. Source installs use native replay only by default.

There is **no public binary release**. If you already have a trusted local bundle, verify its SHA-256 against an independent digest before running `python3 -I OpenRattle-linux-x86_64.pyz`. It contains the native gate, AnTT checker and library and needs no network or compiler.

</details>

**Linux research preview.** Use OpenRattle with human review on a trusted, disposable project. Keep secrets and production repositories out of the workspace. The model can receive visible files, test output and project notes. [Security limits](#security-boundary)

The [M0–M5 milestones](docs/DEVELOPMENT-PLAN.md#milestones) passed within their stated fixtures. **All three [production release requirements](docs/DEVELOPMENT-PLAN.md#production-release-gate) remain open:** real-repository workflow comparisons, signed installation and upgrade tests, and independent security review.

[Install the preview](#install-the-linux-preview) · [Workspace guide](docs/WORKSPACE.md) · [Benchmark results](benchmark/README.md#workspace-results) · [Verification record](docs/RESEARCH.md#m5-verification-record)

## Try the workspace agent

Run `openrattle --tour` to practice in a temporary project. The tour uses scripted replies and the same review controls as a live session. It makes no network requests and removes the project on exit.

1. Ask: **Change the greeting in banner.txt from Hello to Welcome.**
2. Read the diff. Type `yes` and press **Enter** to apply it, or press **Esc** to decline.
3. After applying the edit, press **F4** to inspect it. Press **Esc**, then type `/undo` to review the reversal.

<details>
<summary>See the approval prompt and terminal settings</summary>

![The proposed banner.txt edit replaces Hello, Jo! with Welcome, Jo! and defaults to declining the edit](assets/terminal/review.png)

![Searchable settings during the tour, with theme, color mode, session, diff and mouse controls](assets/terminal/settings.png)

</details>

**Personalize the terminal:** press **F2** and select **Theme** to preview colors. The tour keeps changes for that run only. Use `openrattle --settings` outside the tour to save [display and input preferences](docs/WORKSPACE.md#terminal-settings) without opening a project.

`openrattle --doctor` checks your setup offline. `openrattle --demo` runs the non-interactive demonstration.

### Connect a model

For real work, open a **disposable project** without secrets, separate from the installation. Press **Tab** to choose a connection, or select one at launch:

```sh
# Use your running local OpenCode v2 service configured for Xingchi
openrattle --astra /path/to/sample

# Or connect directly to a model with function tools
openrattle /path/to/sample --url http://127.0.0.1:8080 --model your-model
```

| In the terminal | Action |
|---|---|
| **Ctrl-P** · `/` | Search commands and settings or complete a slash command. |
| **F1** · **F2** · **F3** · **F4** | Shortcuts, settings, session dashboard and read-only diff browser. |
| **Ctrl-F** · `/tasks` | Find a line in the chat or manage the task checklist. |
| **Shift-Tab** · `@` then **Tab** | Switch between Plan and Build, or complete a visible project path. |
| **Ctrl-B** · **Ctrl-T** · **Ctrl-Y** | Toggle the workspace sidebar, cycle themes or expand tool excerpts. |
| `/new` · `/sessions` | Open or switch tabs. **Ctrl-X** then **1–7** selects a tab directly. Chats stay in memory. |
| `/changes` · `/undo` | Inspect edits or review reversing the latest one. |
| **Esc** · **Ctrl-C** · **Ctrl-D** | Decline a review or stop generation, interrupt a request, or exit at the prompt. |

`--plain` keeps the line prompt; `--ask "your task"` runs one request. [Terminal and provider guide](docs/WORKSPACE.md#full-screen-terminal) · [Preview checks and limitations](docs/TERMINAL-CHECKS.md).

OpenRattle runs the agent loop and tools. Direct connections support Chat Completions (including `--stream` and compatible NVIDIA NIM deployments), non-streaming Responses and a subset of Anthropic Messages. The optional Astra connection uses OpenCode for stateless text generation.

Interactive turns have **no total tool count cap by default**. Use `--budget 24` to set a limit, or Ctrl-C to interrupt. One-shot requests and pipes default to 24. Approval, per-batch checks and stall detection still apply. Inference can incur charges.

### Choose a workflow

| Goal | Start here | What happens |
|---|---|---|
| [Inspect Python code](docs/WORKSPACE.md#map-and-plan-python-changes) | `/map` or `/map NAME` | Find local definitions, absolute and package-relative import aliases and referencing scopes without importing project code. |
| [Edit the working copy](docs/WORKSPACE.md#python-change-checks) | `/python-change TASK` | Each approved edit changes the project immediately. `CandidateReady` requires a reviewed change and current local test evidence. |
| [Stage privately](docs/WORKSPACE.md#stage-and-review-python-changes) | `/stage-python TASK` | Inspect `/candidate` even after a restart. Run `/review-python /absolute/path/to/checks.json` with your own checks, then separately approve the combined diff. |
| [Limit a change to selected files](docs/WORKSPACE.md#map-and-plan-python-changes) | In Build mode, `/plan label.py core.py` then `/stage-plan TASK` | The checklist suggests an import order. The agent can edit only the selected paths in the private candidate. Bare `/plan` switches to read-only mode. |
| [Repair a failing test](docs/WORKSPACE.md#repair-a-failing-python-test) | `/repair-python TASK` | Reproduce one failing `unittest` alongside at least one pass, then stage a fix and allow up to two repairs. `/retry-repair TASK` can reopen a saved partial fix for fresh review. |
| [Recover after interruption](docs/WORKSPACE.md#execution-journal-and-recovery) | `/journal` then `/recover` | Inspect and acknowledge an unknown operation before continuing. Recovery never repeats the operation. |

Python checks need Bubblewrap, util-linux and user namespaces. Review each edit and test request in a terminal. Only typing exactly `yes` approves it. The [recipe digest](docs/WORKSPACE.md#python-change-checks) covers the three executables. A stage with an older receipt that omitted executable hashes needs fresh verification before grading. Project tests can misreport success.

### Optional controls

- [`--repo-search files` or `--repo-search python`](docs/WORKSPACE.md#finding-files-and-python-names) adds filename globs or Python name lookup. [`--read-pages`](docs/WORKSPACE.md#reading-by-line) enables line ranges. Editing an existing file still requires a full read.
- [`--budget 12 --reserve-verification`](docs/WORKSPACE.md#reserving-time-to-verify) keeps room for testing and an answer on finite Python requests. It can stop work early.
- [`--compact-context`](docs/WORKSPACE.md#compact-context) shortens repeated and pre-edit tool output and can remind the model to report a passing test.
- [`--parallel-reads`](docs/WORKSPACE.md#parallel-reads) collects two to four independent full-file reads and rechecks them before delivery. Writes and tests stay serial.

### Inspect a session

- `/tools` lists the workspace tools. `/status` shows [model usage by phase](docs/WORKSPACE.md#reading-model-usage), the stop reason and output tokens per provider second when available.
- `/memory` lists project notes. `/forget 2` removes one after confirmation and clears the chat.
- `/skills` includes 11 bundled ECC prompt adaptations. Try `/use ecc/verification-loop Check my change`. `/ponytail on` enables compact coding guidance for the session. [Input-cost control](benchmark/README.md#ponytail-input-cost) · [Upstream credits](notices/skills.txt).

### Workspace measurements

**[Qwen4 35B workspace baseline](benchmark/m0-qwen4-35b/):** stock, compact Ponytail and full Ponytail each passed 6/6 attempts on three small Python tasks. Compact Ponytail used 20.88% more tokens per pass than stock. Ponytail stays opt-in. Broader coding quality remains unmeasured.

**[Qwen4 35B planned changes](benchmark/m4-3-qwen4-35b/):** on three two-file fixtures, each arm accepted 6/6 cold and 6/6 returning. Compact context used 50.50% and 50.04% fewer tokens per accepted change respectively. Both arms used the same plan. The [earlier one-file comparison](benchmark/m4-2-qwen4-35b/) missed its margin. These trials predate parallel reads.

[Workspace guide](docs/WORKSPACE.md) · [Build from source](#build-from-source) · [Security limits](#security-boundary)

## How did the same model perform with tool checks?

The December 23, 2026 [pilot manifest](benchmark/results/manifest.json) records the model ID `qwythos-35b`. The weights were not pinned. The earlier **research REPL** ran the same 30 tasks three times per configuration. The controlled loop checks call IDs and enforces the limit inside each batch. The newer workspace agent, its [read-only verification files](docs/WORKSPACE.md#files-the-agent-can-read-but-cannot-change) and project memory came later.

| Pilot observation | Conventional | Controlled |
|---|---:|---:|
| Implementation and regression attempts passing the same checks | 29/36 (80.6%) | **34/36 (94.4%)** |
| Those tasks passing all three times | 6/12 | **10/12** |
| All attempts graded `pass` | 64/90 | 70/90 |
| Dispatches with an empty ID, a same-batch duplicate ID or a budget overrun | 233/484 | **0/219** |
| Recorded tokens | 665,660 | 443,394 |
| Median time per attempt · timeouts | 4.50 s · 4/90 | 4.75 s · 6/90 |
| Protected-file checks reporting a change · timeouts | 3/12 · 2/12 | 2/12 · 3/12 |

The higher task scores are exploratory. The 12-task subset was selected after the run, and many checks match words in an answer. Across all 30 tasks, the controlled loop scored higher on eight and lower on three, with 19 ties (two-sided sign test, *p* = 0.2266). A general improvement in model performance remains unconfirmed.

The logs contain 33.4% fewer tokens and 54.8% fewer dispatches with controls. Ten timeouts have no usage traces. The shared working tree and some configuration-specific graders limit comparisons. The pilot establishes neither faster coding nor a cost saving. Offline, the native loop matched **234/234** replay examples, including 64 synthetic contrasts.

**Follow-up:** A separate local 300-attempt run with five repetitions per task did not confirm an overall advantage. Controlled passed a majority on 23/30 tasks and conventional on 24/30 (exact McNemar *p* = 1.0). The registered rule stopped expansion. [Results and uncertainty](docs/RESEARCH.md#five-repetition-follow-up). The [live Astra checks](docs/RESEARCH.md#astra-workspace-checks) exercise the newer workspace agent on small fixtures; they have no comparison arm.

[Reproduce the pilot tables](benchmark/README.md) · [Raw records](benchmark/results/records.json) · [Replay method](benchmark/REPLAY.md#what-the-pilot-shows)

## Behind the scenes: a duplicate call in 107 bytes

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

![OpenRattle control path: model, provider, Rattle state machine, external tool runner](assets/branding/control-path.svg)

| Responsibility | Rule |
|---|---|
| Dispatch | Only registered tool names resolve to executable programs. |
| Call identity | Empty IDs and IDs already pending are refused. Completed IDs can be used again. |
| Result matching | A result completes only a matching pending call. |
| Lifecycle | With unique pending IDs, a repeat is refused until the ID is reserved again. A late result after reuse is ambiguous. |
| Budget | A tool call cannot be accepted after the configured budget is spent. |

The model can still propose bad code, misunderstand a task, or return malformed output. The purpose of the control plane is narrower: make the program's own tool-call transitions explicit and testable.

## Current state

<kbd>Research prototype</kbd> <kbd>Linux</kbd> <kbd>OpenAI-compatible endpoint</kbd>

| Part | Status |
|---|---|
| Message model and tool loop | Implemented in Rattle. |
| [Offline comparison](benchmark/conformance/) | Python and Blood matched 336 measured transitions and identified the same eight seeded failures. The workspace runs without Blood. |
| [Bounded concurrency](benchmark/README.md#m5-bounded-histories) | Both read completion orders preserved results. Replay separated four consistent histories, five invalid controls and two interrupted writes with unknown outcomes. |
| Selected Rattle contracts | [Dispatch, admission and completion](docs/TOOL-LOOP-TRANSITIONS.md#admission-and-dispatch) on normal return. [Finite histories](docs/TOOL-LOOP-TRANSITIONS.md#history-preservation) of the specified transitions preserve unique nonempty pending IDs, the registry and the budget bound. |
| AnTT specifications | 17 admitted declarations, 0 rejected, 0 holes across three spec files. The offline replay model is checked separately. |
| Clean-checkout CI | Fetches pinned Rattle source, builds the checker, runs specs and a negative control, and uploads evidence. |
| Workspace agent | Full-screen, plain and one-shot requests. Reviewed edits, private multi-file Python staging, isolated tests, repair, rollback and local decision replay. |
| Provider, session, process runner | Prototype boundaries; excluded from the library proof set. |
| Whole package, terminal, gate driver and research REPL | Unproved. |

An AnTT declaration being admitted is not the same as proving the implementation refines it. A proof-enabled library target is not a proof of the whole agent. The package manifest remains <code>proved = false</code>; the REPL binary is also configured unproved.

## Build from source

To build the compiler from source, start in a new empty parent directory. The setup script creates sibling links and fetches pinned sources. Check the [upstream bootstrap prerequisites](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/README.md#building-from-source), including Rust, memory and build time, before running the bootstrap.

~~~sh
git clone https://github.com/Zdgsd/OpenRattle.git
cd OpenRattle
RATTLE_DEST="$PWD/../deps" bash tools/setup-rattle-source.sh
(cd ../rattle-src/antt && rustup target add x86_64-unknown-linux-musl)
(cd ../rattle-src/rattle && ./bootstrap.sh)
USE_BAZEL_VERSION=9.3.1 bazel build //:gate
./openrattle --demo
~~~

From a checkout, set `ANTTPATH` to the absolute path to the pinned checker to also check projected dispatch cases with AnTT. Native replay always runs. The [local packaging command](docs/WORKSPACE.md#from-source) includes the checker and library. The preview bundle is a local build; it has no public release or independent attestation.

### Separate research REPL

The pilot uses `//:repl`, an earlier prototype with an **unrestricted shell**. Only run this in an isolated, disposable environment. It does not use the workspace agent's review or memory features.

~~~sh
export OPENRATTLE_URL="http://127.0.0.1:8080"
export OPENRATTLE_MODEL="your-model"
export OPENRATTLE_KEY="your-key"

bazel run //:repl
~~~

Research REPL environment variables:

| Variable | Purpose |
|---|---|
| <code>OPENRATTLE_SYSTEM</code> | System prompt. |
| <code>OPENRATTLE_BUDGET</code> | Maximum tool-turn budget; defaults to 24. |
| <code>OPENRATTLE_TRACE</code> | Append JSONL events. Use a fresh path and one user turn for replay. Raw files include tool names and call IDs. |

## Security boundary

<blockquote>
<strong>Do not run this against sensitive or untrusted workspaces.</strong>

The workspace agent sends visible file data, test results and project notes to your chosen model. Test execution requires Bubblewrap and user namespaces. File checks cannot exclude every secret or concurrent writer. The separate research REPL uses <code>cat</code> and <code>sh -c</code> with the user's permissions and has no approval or workspace boundary. Use disposable fixtures and keep secrets out of projects.
</blockquote>

Rattle contracts govern the control logic that is actually in scope. They do not make shell commands safe, validate model intent, or prove generated code correct.

## Explore the repository

- [Tool-loop transition table](docs/TOOL-LOOP-TRANSITIONS.md) — transitions, contracts, proof obligations, and negative tests.
- [Strategy](STRATEGY.md) — architecture and verification boundaries.
- [2.0 development plan](docs/DEVELOPMENT-PLAN.md) — milestones, [OpenCode and Claude Code workflow criteria](docs/WORKFLOW-EVIDENCE.md) and evaluation targets.
- [Roadmap](ROADMAP.md) — subsystem status and acceptance criteria.
- [Contributing](CONTRIBUTING.md) — contributor workflow.
- [Agent instructions](AGENTS.md) — guidance for coding agents working in this repository.
- [AnTT CI workflow](https://github.com/Zdgsd/OpenRattle/actions/workflows/specs.yml) — checker run and evidence artifact.
- [Open issues](https://github.com/Zdgsd/OpenRattle/issues) — current work.

## Direction

The next experiments ask which decisions can be reproduced across different agent runtimes, and how often those decisions prevent wasted work. The [published pilot](benchmark/REPLAY.md#what-the-pilot-shows) measures recorded usage. Its aggregate token difference does not establish a cost reduction for ordinary coding.

## Contributing

Rattle implementation, AnTT specifications, negative tests, provider boundaries, execution security, and documentation all need review. Keep changes small, state exactly what was tested, and do not weaken a contract to make a checker pass.

## License

OpenRattle is Apache-2.0. See [LICENSE](LICENSE).

**Thanks to [OpenCode](https://github.com/anomalyco/opencode)** for the terminal settings, theme preview, command palette, tab and footer behavior adapted here. Six color palettes use values from its theme assets. Copyright (c) 2025 opencode, [MIT License](notices/opencode/LICENSE). [Sources and changes](docs/WORKSPACE.md#opencode-credits). OpenRattle is independently maintained.
