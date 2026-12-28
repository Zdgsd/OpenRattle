<p align="center">
  <img src="assets/branding/openrattle-icon.svg" width="112" alt="OpenRattle mechanical R icon">
</p>

<h1 align="center">OpenRattle</h1>

<p align="center"><strong>A coding agent that turns tool mistakes into regression tests.</strong></p>

<p align="center">Review each edit. Keep project habits. Replay past decisions before the next session.</p>

<p align="center">
  <a href="https://github.com/Zdgsd/OpenRattle/actions/workflows/specs.yml"><img src="https://github.com/Zdgsd/OpenRattle/actions/workflows/specs.yml/badge.svg?branch=main" alt="AnTT specifications CI on main"></a>
  <a href="https://github.com/Zdgsd/OpenRattle/blob/main/LICENSE"><img src="https://img.shields.io/github/license/Zdgsd/OpenRattle" alt="Apache-2.0 license"></a>
</p>

<p align="center">
  <img src="assets/branding/control-path.svg" alt="OpenRattle control path: model, provider, Rattle state machine, external tool runner" width="100%">
</p>

---

**Linux research preview.** Use OpenRattle with human review on a trusted, disposable project. Keep secrets and production repositories out of the workspace. The model can receive visible files, test output and project notes. [Security limits](#security-boundary)

The [M0–M5 milestones](docs/DEVELOPMENT-PLAN.md#milestones) passed within their stated fixtures. **All three [production release requirements](docs/DEVELOPMENT-PLAN.md#production-release-gate) remain open:** real-repository workflow comparisons, signed installation and upgrade tests, and independent security review.

[Install the preview](#install-the-linux-preview) · [Workspace guide](docs/WORKSPACE.md) · [Benchmark results](benchmark/README.md#workspace-results) · [Verification record](docs/RESEARCH.md#m5-verification-record)

## Try the workspace agent

The commands below cover the research checkout. The [Linux installation instructions](#install-the-linux-preview) pin `01ea63a`, which includes staged Python changes, recovery and optional parallel reads. Executable hashing, phase-level usage reports and package-relative map links require the [updated local sources](plans/openrattle-2.0.md#wave-5--local-changes-on-7014f4e). When updating an existing checkout, rebuild `//:gate` alongside the CLI.

From an extracted Linux x86-64 bundle or a checkout built with `bazel build //:gate`:

```sh
./openrattle --demo
```

The demo runs offline in a temporary directory with scripted replies and approvals. Another editor changes the file during review. OpenRattle refuses the stale change, accepts a freshly reviewed diff, saves a reusable workflow and rechecks the incident when the project reopens.

For a real session, choose a **disposable project** outside the installation. With Python 3.10+ and a UTF-8 terminal, the full-screen interface opens automatically. Choose a model connection:

```sh
# Use your running local OpenCode v2 service configured for Xingchi
./openrattle --astra --workspace /path/to/sample

# Or connect directly to a model with function tools
./openrattle --workspace /path/to/sample --url http://127.0.0.1:8080 --model your-model
```

Type a request or press `/` to see commands. Use **Tab** to complete a command, **Ctrl-O** to add a line, **↑ / ↓** for history and **PgUp / PgDn** to scroll. Review each diff and test request before typing `yes`. Inspect `/changes`, reverse the latest edit with `/undo`, or check usage and elapsed time with `/status`. `--plain` keeps the line prompt; `--ask "your task"` runs one request. [Terminal and provider guide](docs/WORKSPACE.md#full-screen-terminal).

OpenRattle runs the agent loop and tools. Direct connections support non-streaming Chat Completions (including compatible NVIDIA NIM deployments), Responses and a subset of Anthropic Messages. The optional Astra connection uses OpenCode for stateless text generation.

Interactive turns have **no total tool count cap by default**. Use `--budget 24` to set a limit, or Ctrl-C to interrupt. One-shot requests and pipes default to 24. Approval, per-batch checks and stall detection still apply. Inference can incur charges.

### Choose a workflow

| Goal | Start here | What happens |
|---|---|---|
| [Inspect Python code](docs/WORKSPACE.md#map-and-plan-python-changes) | `/map` or `/map NAME` | Find local definitions, absolute and package-relative import aliases and referencing scopes without importing project code. |
| [Edit the working copy](docs/WORKSPACE.md#python-change-checks) | `/python-change TASK` | Each approved edit changes the project immediately. `CandidateReady` requires a reviewed change and current local test evidence. |
| [Stage privately](docs/WORKSPACE.md#stage-and-review-python-changes) | `/stage-python TASK` | Inspect `/candidate` even after a restart. Run `/review-python /absolute/path/to/checks.json` with your own checks, then separately approve the combined diff. |
| [Limit a change to selected files](docs/WORKSPACE.md#map-and-plan-python-changes) | `/plan label.py core.py` then `/stage-plan TASK` | The checklist suggests an import order. The agent can edit only the selected paths in the private candidate. |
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

## Install the Linux preview

This installs the workspace CLI, TUI and bundled prompts for your user. It pins [source revision `01ea63a`](https://github.com/Zdgsd/OpenRattle/tree/01ea63aa490c8cad414612355d7f107a8c6e57c4) and uses the **unsigned community Rattle preview compiler**. Only proceed if you trust [that distribution](https://github.com/rattle-foundation/rattle/releases/tag/v0.1.0-preview.2). The checksum checks the download against the tested archive. To build the compiler yourself, see [Build from source](#build-from-source).

Requirements: Linux x86-64 with AVX2, Bash, Python 3.10+ with `curses`, Git, curl, GNU tar with xz, `sha256sum`, build tools and Bazelisk available as `bazel` (or Bazel 9.3.1). The build needs network access. No API key or root access is needed to install or run the demo. The optional test tool also needs [Bubblewrap, util-linux and user namespaces](docs/WORKSPACE.md#execution-limits).

```bash
(
  set -eu
  mkdir -p "$HOME/.local/opt" "$HOME/.local/bin"
  mkdir "$HOME/.local/opt/openrattle-preview"
  cd "$HOME/.local/opt/openrattle-preview"
  git clone --no-checkout https://github.com/Zdgsd/OpenRattle.git src
  cd src
  git checkout --detach 01ea63aa490c8cad414612355d7f107a8c6e57c4
  RATTLE_DEST="$PWD/../deps" bash tools/setup-rattle-source.sh
  curl -q -fsSL --proto '=https' --proto-redir '=https' \
    https://github.com/rattle-foundation/rattle/releases/download/v0.1.0-preview.2/rattle-x86_64-linux.tar.xz \
    -o ../compiler.tar.xz
  echo '66f6d9ab1eab50afab4fb327db193996cc01487e0e582042742ddf9201189d79  ../compiler.tar.xz' | sha256sum -c -
  mkdir -p ../rattle-src/rattle/build
  tar -xJf ../compiler.tar.xz -C ../rattle-src/rattle/build --strip-components=1 rattle-x86_64-linux/rattle
  USE_BAZEL_VERSION=9.3.1 bazel build --lockfile_mode=off --jobs=4 --noshow_progress //:gate
  ./openrattle --demo
  ln -sT "$PWD/openrattle" "$HOME/.local/bin/openrattle"
)
```

The commands stop on an existing preview directory or launcher. Keep the checkout and Bazel output in place. Use `~/.local/bin/openrattle` if that directory is outside your `PATH`. Try the interactive terminal from a **separate disposable project**:

```bash
~/.local/bin/openrattle --tui --astra --workspace /path/to/sample
```

`--astra` requires your own running local OpenCode v2 service configured for Xingchi. For a direct connection use `--url` and `--model` instead. [Provider setup and approval controls](docs/WORKSPACE.md#choose-a-model). Keep keys out of commands, project files and chat.

## Build from source

To build the compiler from source, start in a new empty parent directory. The setup script creates sibling links and fetches pinned sources. Check the [upstream bootstrap prerequisites](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/README.md#building-from-source), including Rust, memory and build time, before running the bootstrap.

~~~sh
git clone --no-checkout https://github.com/Zdgsd/OpenRattle.git
cd OpenRattle
git checkout --detach 01ea63aa490c8cad414612355d7f107a8c6e57c4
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

Apache-2.0. See [LICENSE](LICENSE).
