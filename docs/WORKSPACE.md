# OpenRattle workspace agent

Try a real review without an account. Start the installed command and type any request to change the greeting. Enter `yes` to apply it, `/changes` to inspect it, `/undo` to review a reversal and `/quit` to leave. The tour uses a temporary project, scripted replies and the normal gate. It never contacts a model.

```sh
openrattle --tour
```

For the automated demo, use `openrattle --demo`. A scripted model repeats an ID, requests an edit while someone else changes the file, then gets stuck reading. Approvals are simulated **only in the demo**. Watch the original proposal fail, the corrected one preserve the other edit, and a new session replay the cases. The demo needs no network and removes its files on exit.

## Installation and upgrades

Use a trusted glibc Linux x86-64 machine with Python 3.10+ and `curses`. Verify any downloaded installer against a trusted external digest **before executing it**. The local offline build has no public release or independent attestation. A digest inside an archive checks consistency only.

- **Offline installer:** `python3 -I OpenRattle-linux-x86_64.pyz`. The file contains the agent, native gate, AnTT checker, library and license notices. No downloads.
- **Source checkout containing `install.py`:** run `./install.py`. This uses network access and a temporary build directory with executable storage. On Ubuntu, the build prerequisites include `build-essential`, `binutils`, `git`, `curl`, `patch`, `unzip`, CA certificates and Python. It fetches the pinned Rattle and rattle-json sources, checksum-checks Bazel 9.3.1 and the unsigned AVX2 community preview compiler, and builds the gate. No sibling directories or installed Bazel required. `./install.py --from-build` instead uses your already built, trusted `bazel-bin/gate` offline. Both source options install native replay without bundling AnTT.
- **Start:** `openrattle --doctor` exercises the native controls without opening a project or contacting a model. It checks for the sandbox executables; a successful isolated test also requires working user namespaces. Use `~/.local/bin/openrattle` if your shell has not picked up `~/.local/bin`.

The installer checks the file manifest and runs the demo before activating a build under `~/.local/opt/openrattle-versions/`. Repeating the command rechecks an existing build or switches `~/.local/bin/openrattle` to a newly staged build. The installer leaves unrelated launchers alone. `--replace-preview` accepts a previous preview symlink at the documented location. It keeps the original directory. No changes are made to your shell profile or project memory.

For rollback, run the previous directory's `openrattle` directly or rerun its trusted installer. To uninstall, inspect `readlink ~/.local/bin/openrattle` and remove only the managed symlink and build directories you recognize. User notes and case records remain in your private state directory.

## Work on a project

Use a **separate, disposable project** with no sensitive data. Start `openrattle /path/to/sample`, `openrattle --workspace /path/to/sample` or `openrattle` inside it. From your home directory or the installation, the full-screen prompt offers a project path or Enter for the tour. No pip packages, compiler or model are needed to replay cases. From a built checkout or extracted archive, replace `openrattle` with `./openrattle`.

### Full-screen terminal

On an interactive terminal with `curses` and cursor positioning, OpenRattle opens the full-screen interface automatically. `--tui` requires this mode; `--plain` keeps the line prompt and normal scrollback. Pipes, `--check`, `--demo` and one-shot requests use plain output. Use a UTF-8 terminal at least 48 columns wide and 12 rows high. `NO_COLOR` disables the color accents.

The project chooser, workspace and offline tour open with a wing beside a short introduction. The full 32×16 wing fits at 76×24 and above. Smaller windows use a compact wing. As you type, the prompt and completion list take priority. If the wing appears as boxes, use a terminal font with Unicode Braille support.

| Key | Action |
|---|---|
| Enter · Ctrl-O | Send the draft or insert a newline. Terminals with bracketed paste keep a pasted block in one draft. |
| ↑ / ↓ | Recall a request or command from this session. While choosing a slash command, move through matches. |
| Ctrl-P · `/` | Search commands and settings, or type a slash command. ↑/↓ select, Tab completes, Enter chooses. Esc closes the palette or clears the draft. |
| F1 · F2 · F3 · F4 | Open `/keys`, `/settings`, `/dashboard` or `/diff`. Use the slash command if your terminal intercepts function keys. |
| Ctrl-X then N, L or 1–7 | Within two seconds, create a tab, list chats or switch to a numbered tab. Drafts follow their tabs. |
| Ctrl-F · `/find` | Find and jump to a displayed line in the current chat. Searches the last 4,096 rendered lines; expand tool details first to include excerpts. |
| Tab · Shift-Tab | Pick a model when there is no completion, or switch between Build and Plan. |
| `@` then Tab | Complete a visible name from the current directory. Complete a folder to list its children. This inserts text; the model must still request a read. |
| Ctrl-B · Ctrl-Y | Toggle the workspace sidebar (106×20 or larger) or expand read, search and list excerpts (first 2,048 characters). |
| Ctrl-T | Cycle themes. `/theme` previews a selection before saving it. Terminals with fewer than 256 colors use their own palette. |
| ← / → · Home / End · Ctrl-U | Move the cursor, jump to either end or clear to the left. |
| PgUp / PgDn · mouse wheel | Scroll the transcript or page through a proposed change. Reach the final page before approval. A resize resets the review. |
| `yes` then Enter | Approve the displayed operation. Empty Enter or Esc declines. Each review starts with fresh input; history and bracketed paste cannot supply approval. |
| Esc · Ctrl-C · Ctrl-D | Stop waiting for a model, interrupt the current request, or exit at the prompt. Completed edits stay on disk. |

Interactive requests have **no total tool count cap by default**. Use `--budget 24` to bound tool attempts on a metered endpoint. From an unlimited start, changing the tool limit in settings first selects 24; Ctrl-R restores the launch limit.

The sidebar shows actual attempts per request, reported usage, local check scope, session edits and your task list. Model answers support headings, bullets, bold, inline code and fenced code highlighting. Approval views show the literal current proposal. The screen keeps up to 64 inputs and 200 recent messages in memory. `/clear` also clears the screen history and saved chats. Chats and undo do not survive restart. Review and approve only in a trusted terminal. A paste from a terminal without bracketed paste support can send multiple inputs.

### Terminal settings

Use `openrattle --settings` without opening a project or contacting a model. **F2** and `/settings` also work at the project chooser and in a workspace. Type to filter by name, category or description. Use ↑/↓, PgUp/PgDn or Home/End to navigate. ←/→ changes a value immediately, **Ctrl-R** resets the selected preference, **Ctrl-U** clears the search, **Esc** closes the panel. Press Enter on **Theme** to browse live previews; Enter applies one and Esc restores the previous theme.

| Group | Controls |
|---|---|
| Appearance | OpenRattle, OpenCode, Catppuccin, Gruvbox, Nord, Solarized, Tokyo Night or terminal colors; dark/light variants for built-ins; animated or static activity indicator. |
| Session | Automatic or hidden sidebar, scrollbar, Markdown source or rendering, tool excerpts, tab visibility. |
| Diffs | Automatic, split or unified layout and file list for `/diff`. Approvals always use the full literal proposal. |
| Input and alerts | Mouse capture, wheel speed (1–10 lines), prompt hints and an optional terminal bell on review. Disabling hints leaves approval instructions visible. |
| Agent · this run only | Switch Plan/Build or model, lower or restore the request limit up to the launch cap, toggle streaming for Chat Completions. Only shown in a workspace. Review is mandatory. |

The 14 display and input preferences are stored on change in `$XDG_CONFIG_HOME/openrattle/cli.json` (default `~/.config/openrattle/cli.json`). The directory is private (0700) and the file is written atomically (0600). OpenRattle reads its own allowlisted settings at startup. It ignores project-local preferences. Damaged, linked or non-private files cause a warning and are left alone. The tour changes settings in memory only. The file never stores model names, endpoints, credentials, prompts, history or permission decisions. `OPENRATTLE_THEME` overrides the starting theme; `paper` and `charcoal` remain aliases for the light and dark OpenRattle variants. `NO_COLOR` keeps the terminal monochrome.

### Inspect the session

- **F3** opens the dashboard. Use Tab, ←/→, 1–6 or a click to change pages. Session shows the model, host, mode, budget and latest result. Token totals and input/output counts appear only when supported by the replies. Activity lists the last 32 request summaries and up to 96 tool outcomes for this run. Context shows cached reads and counts of messages, notes and skills. Checks explains replay, test dependencies and unproved boundaries. Keys and About list controls and upstream credits. `/activity`, `/context`, `/keys` and `/about` jump to these pages.
- **F4** opens a read-only browser of applied edits still on the undo stack, initially at the newest edit. Earlier changes to the same path remain separate. `n`/`p` selects an edit, `[`/`]` moves between hunks, `u` switches layouts if there is room, ↑/↓ or `j`/`k` scrolls and `q` or Esc closes. It uses the saved proposals, never reads Git or the current files, and cannot approve an operation. `/changes` still prints edits in the chat.
- **`/tasks`** opens the local checklist. Enter toggles a task or opens **Add a task**; Esc returns to the chat. `/todo TEXT` and `/done N` work from both prompts. Checklist entries are human notes, separate from test and tool results.

### Choose a model

Press Tab or use `/models` to select a configured direct model, Astra or **Connect**. Connect accepts a trusted endpoint URL and model ID for this run without an API key. It never reuses another endpoint's key. To connect to a service that requires a key, configure `OPENRATTLE_KEY` and the matching endpoint before launching. Never paste credentials into the UI. Model changes clear chats and read snapshots. **Saved project notes go to the new model.** Inspect them with `/memory` before switching.

For GPT-6.3 Astra with an existing Xingchi connection, start the local OpenCode v2 service with the `xingchiapi` provider configured, then run:

```sh
openrattle --astra /path/to/sample
```

`--astra` requests `gpt-6.3-astra` with variant `low` through the local `/api/experimental/generate/text` endpoint (tested with OpenCode 2.6.7). It reads the local service password from a private, user-owned `$XDG_STATE_HOME/opencode/service.json` (default `~/.local/state/opencode/service.json`) and uses it only to authenticate to the registered loopback address. The provider key stays with that service. OpenRattle sends its instructions, tool descriptions and transcript, parses a JSON answer or tool batch and runs its own dispatch, review and tests. It does not open an OpenCode agent session. Trust the local service and its provider settings. Its experimental API may change. This option ignores `OPENRATTLE_URL`, `OPENRATTLE_MODEL` and `OPENRATTLE_KEY`.

For direct tools, select a model that supports function calls. The current checkout defaults to `http://127.0.0.1:8080` and `qwen4-35b` (Qwen4 35B). `--model` takes precedence over the environment. Older preview bundles may have a different default. This is a request ID; only the [workspace benchmark](../benchmark/README.md#m0-workspace-calibration) checks local weight digests.

Set `OPENRATTLE_KEY` privately for the selected endpoint. Replace the example IDs with models available to your account or deployment:

```sh
./openrattle --workspace /path/to/sample --url http://127.0.0.1:8080 --model your-model --stream
./openrattle --workspace /path/to/sample --url https://api.openai.com/v1/responses --model your-openai-model
./openrattle --workspace /path/to/sample --url https://api.anthropic.com/v1/messages --model your-claude-model
./openrattle --workspace /path/to/sample --url https://integrate.api.nvidia.com/v1 --model vendor/model
./openrattle --workspace /path/to/sample --astra --ask "Find the function that builds the greeting."
```

You can also set `OPENRATTLE_URL`, `OPENRATTLE_MODEL` and, when required, `OPENRATTLE_KEY` in the launching environment. A host or `/v1` base selects Chat Completions, including compatible NVIDIA NIM deployments. A path ending in `/responses` selects Responses with `store: false`. Both use bearer authentication. A path ending in `/v1/messages` selects Anthropic Messages with `x-api-key`, version `2023-06-01` and a 4,096-token output limit. The adapters have local protocol tests. Live service and model compatibility varies; use a small disposable fixture first.

`/status` counts provider-reported tokens across the whole turn, including the final answer. A tool batch costs one model request and one tool attempt per charged call. A rejected reply can still have a valid token count. Chat Completions and Responses include cached input and reasoning within the input and output counts. Messages reports fresh input, cache creation and cache reads separately; OpenRattle adds each once. These counts do not establish the price of a request.

HTTP is limited to loopback; remote endpoints require HTTPS. Redirects are refused. Choose an endpoint you trust: **the model can request visible files and receives tool results, test output and saved project notes**. The terminal makes no separate learning or telemetry requests.

Supply comma-separated model IDs in `OPENRATTLE_MODELS` to add choices at the configured endpoint. `/model ID` selects a direct model. `--stream` opts into single-choice Chat Completions SSE. Only provisional text appears while receiving events. Tools wait for the final reason, `[DONE]`, structured parsing and dispatch. Astra, Messages and Responses return complete replies. Esc discards a pending reply and asks the active socket to shut down; DNS and connection setup can take longer to finish. The provider may still process or bill a request it already received.

`--ask` sends one task and exits. Use it for non-sensitive prompts: arguments may be visible in process listings and shell history. Exit 0 means the model answered. Inspect the results to judge correctness. A failed model request clears chat and read snapshots. During an interactive session, review `/changes` and use `/undo` as needed before retrying. The terminal does not automatically resend the request.

Start with a request such as `Read greeting.py, change the welcome text, and run the Python tests.` The model gets five tools:

| Tool | What happens |
|---|---|
| `list` | List a visible directory (`.` for the root), up to 256 entries. |
| `read` | Read a single UTF-8 text file up to 64 KiB. With `--read-pages`, the model can [request a line range](#reading-by-line). |
| `search` | Find literal text under a directory, up to 512 entries and 32 results. `--repo-search` adds [filename and Python name lookup](#finding-files-and-python-names). |
| `edit` | After a read, propose a unique exact replacement. An empty original creates a file in an existing directory or fills a file read as empty. Review the diff. Only typing `yes` in a terminal approves that proposal. |
| `test` | Request approval to run Python `unittest` discovery in Bubblewrap on a read-only snapshot of visible `.py` files. The reviewed snapshot must still match before execution. |

Approvals require exactly `yes`, including in `--plain` and one-shot requests. Extra spaces, different case and piped input cannot approve an operation. Declining an edit or test stops the request. Ctrl-C interrupts the foreground request; completed edits stay on disk. An edit I/O error stops the batch and clears chat. Check the actual files before retrying, since a write may already have taken effect.

`--budget N` or `OPENRATTLE_BUDGET` sets the attempted calls **per request**. Use any positive integer or `unlimited`. With interactive input and output the default is `unlimited`; `--ask`, `--python-change`, `--stage-python` and pipes default to 24. Each reply can contain up to 64 calls. Multiple batches can continue beyond 64. Every refusal counts. At a finite limit the remaining calls are skipped and the turn stops without another model request. Incomplete turns are omitted from chat history. An uncapped turn can keep incurring provider charges until completion, refusal, pause, failure or interruption. It has no spend limit.

### Reading model usage

`/status` and `/journal` group model requests by the state **before** the call and what came back. `initial` runs through the request that first edits a file. Later requests are `after edit` until a test receipt exists, then `after test` until an edit or test retry clears it. During a staged repair, `repair` covers follow-up requests after a qualifying failed change until a pass. The original test, restore and developer checks make no model requests. A phase describes the context the model saw. It cannot certify that a test passed or remains current.

For example, two tool batches before the first edit takes effect, two more before a test result and one final answer can produce:

```text
initial · tools ×2 · 14 tokens · 10 input · 4 output
after edit · tools ×2 · 14 tokens · 10 input · 4 output
after test · answer ×1 · 13 tokens · 10 input · 3 output
```

These illustrative counts sum to 41 tokens, including 11 output. A missing or contradictory total makes the turn's usage unknown. An interrupted turn also withholds its total and rate. `observed` gives the subtotal for the counted replies in a group; `missing` counts requests with no reliable total. A detail such as cached input appears only when available for every counted reply in that group. Missing output suppresses throughput. The stop reason distinguishes timeout, model error, budget, refusal, interruption and specific pauses such as repeated reads. An answer can still leave a change unverified.

### Finding files and Python names

Try `./openrattle --workspace /path/to/sample --repo-search python --read-pages` with your usual model options. Ask `Find the definition of normalize and show me where the tests call it.` Check `/tools` to see which search modes are enabled. The model chooses the calls. Every search spends one tool attempt.

| Option | Example `search` arguments | Result |
|---|---|---|
| Any session | `{"path":".","text":"normalize("}` | Literal substring matches in visible text files, including comments. |
| `--repo-search files` or `python` | `{"path":"tests","mode":"glob","text":"test_*.py"}` | Matching project-relative file names anywhere under `tests`. |
| `--repo-search python` | `{"path":".","mode":"definition","text":"normalize"}` | The name following `def` or `class` in `.py` files, including methods and nested definitions. |
| `--repo-search python` | `{"path":"tests","mode":"reference","text":"normalize"}` | Other occurrences of that name as a Python token, including imports, assignments and attributes. |

Globs match the **filename** with case-sensitive `*`, `?` and bracket patterns. Set `path` to the starting directory and omit slashes from the pattern. The glob uses the same listings as `list`; a matching name can still be unreadable or too large. Search sees the private versions during a staged request. A result never supplies the full read needed for an edit.

For Python, use a single identifier. The standard library tokenizer skips ordinary strings and comments. It cannot distinguish unrelated bindings of the same name or follow aliases. Tokens inside f-strings depend on the Python version. Files with tokenization errors or lone carriage returns are skipped with a count. Tokenization does not establish that the file is valid Python. OpenRattle never imports project modules to search them.

Content searches skip unavailable, binary, oversized and non-UTF-8 files. They show one snippet per matching line, up to 240 characters. Queries take 1–160 printable characters. The usual directory limits apply, and a search reports truncation at 32 results, beyond 512 visited entries or before tokenizing more than 256 KiB of Python source containing the query. Narrow `path` if that happens. The extra fields increase prompt size and are off by default.

### Reading by line

For a lookup in a longer file, start `./openrattle --read-pages --workspace /path/to/sample` with your usual model options. Try `Search for def normalize, read its next ten lines and explain the return value.` The model can use `read` with `{"path":"sample.py","offset":50,"limit":10}` to see lines 50–59. `/tools` shows whether the extra fields are enabled. Both fields are optional integers. When either is present, `offset` defaults to 1 and `limit` to 100 (maximum 200). Search and read count lines from 1 using LF. The result includes the actual range and total line count.

The agent still loads the entire bounded file locally. It sends only the requested page for that call. The same visibility, UTF-8 and 64 KiB limits apply. Every page costs a tool attempt. A page cannot establish an edit snapshot, even when it spans the file. The model must omit both options to read the whole file before editing. It can still request complete files. This option adds [schema overhead](../benchmark/README.md#m4-scripted-range-read-control) to every direct model request.

With pages enabled, a refused replacement that needs a full read tells the model to omit `offset` and `limit`. For a Python change with a finite budget, it also gives the remaining attempts at that call. Later calls in the same batch spend from that count. Leave at least one attempt unused after testing: a final answer requires room for another model request. A passing test on the last attempt still ends a Python change as `Blocked`.

### Compact context

`--compact-context` shortens earlier successful `read`, `list` and `search` results of at least 256 characters within a request. A later identical tool, arguments and output can replace the older result with a short notice. After a completed edit, an earlier read of that path can be replaced with a request for fresh content. Each result reaches the provider verbatim at least once if another model round runs. The option keeps tool IDs, calls, refusals, test output and user instructions. It does not summarize prior sessions or refresh a file for an edit.

For a Python change with a net edit and a passing test receipt, the option also reminds the model to report the result if finished. The reminder can appear even if another editor changed a file during the test. The readiness check after the answer rechecks the snapshot and recipe. The finite reservation hint takes precedence when active. Review, budget, repeated-read detection and the need to answer still apply. See the [one-file](../benchmark/m4-2-qwen4-35b/) and [planned two-file](../benchmark/m4-3-qwen4-35b/) measurements.

### Parallel reads

`--parallel-reads` allows a batch of **two to four full-file reads** to run together. Rebuild `//:gate` with this CLI. The whole batch must pass dispatch and fit the remaining budget. Calls must have distinct paths and valid path-only arguments. Mixed batches, pages, repeated paths, batches with a refusal or cutoff, and requests with an active verification reservation keep their serial behavior. A staged read sees the private version. Edits, tests and promotion remain serial.

Each read costs one attempt. The collector matches execution IDs, checks the paths and loads the files again to compare content and mode. It returns the group in request order. If a file is missing, unreadable or changed, or the five-second collection deadline expires, the group gives no file contents or edit snapshots. Request fresh reads. Identity errors stop the request. Workers finish before subsequent writes, so a blocked filesystem can delay return past the deadline. An interrupted parallel session clears chat and read snapshots. Check `/journal` for interrupted effects.

Use one writer. Rechecking individual files cannot provide an atomic snapshot against external writes or detect every intervening change. The [recorded schedules](../benchmark/README.md#m5-bounded-histories) cover disposable fixtures. Normal sessions do not export concurrency traces or run Blood.

### Reserving time to verify

On a fresh build of the CLI and `//:gate`, try:

```sh
./openrattle --workspace /path/to/sample --budget 12 --reserve-verification \
  --read-pages --repo-search python --stage-python "Fix the off-by-one error in bounds.py"
```

`--reserve-verification` is off by default. It applies to finite Python change, staging, repair and retry requests. It works with the original search and read tools too. Ordinary chat and unlimited requests keep their usual behavior. The limit counts tool attempts, not seconds or tokens.

With four or fewer attempts left, the model gets a short instruction for that round. The [native gate](TOOL-LOOP-TRANSITIONS.md#workspace-entry-point) checks each eligible proposal, even if a batch began with more room:

- **Before a net edit:** at four attempts, use a full `.py` read if needed. At three, only an edit fits. Creating a new file or editing an already read file can skip the read. A page or search cannot replace a full read.
- **After an edit:** keep two attempts for a fresh test and the answer. An additional edit must also leave two, even if an earlier test passed. After a test, the model can report its result. A failed repair that can continue needs another edit.
- **At one:** only a final answer fits. Answering uses no tool attempt. It still requires an unspent attempt to start the model round.

Every refusal still costs an attempt. A call that conflicts with the reservation stops the request `Blocked` before that operation or the rest of its batch runs. A repair or retry needs at least four attempts to start with this option. Its initial checks and any restored edit still consume budget. The reservation cannot predict the right file, guarantee a valid edit or make the model finish. The agent never runs a test automatically in place of a different request. Review each edit and test, and check `/status` and `/candidate` after a stop.

### Python change checks

Use `/python-change TASK` in the terminal or `./openrattle --workspace /path/to/sample --python-change "Fix the off-by-one error in bounds.py"` from a fresh build. This requests **one reviewed Python change with a local test check**. It requires Bubblewrap and util-linux, restricts edits to `.py` files and keeps the usual approval for every diff and test run. Review the final diff and test coverage yourself. Approved edits go directly to the project and remain there on failure.

Read the `Python change` line after the model's reply. `answered` only describes the conversation. The separate decision is:

| Result | Meaning |
|---|---|
| `CandidateReady` | A reviewed net change remains, the last completed check matches both the current Python snapshot and the reviewed test recipe, and the process exited zero with one clean, positive `unittest` summary. Ready for human review. |
| `VerificationFailed` | The current snapshot's test process exited nonzero. Inspect the output, including possible setup failures. |
| `VerificationIncomplete` | Evidence is missing or stale. Examples include no edit, restored original bytes, no tests, a skipped or ambiguous report, a refused retry or an edit after testing. |
| `Blocked` | For example, a missing isolation tool, denied approval, exhausted budget, provider error, interruption or uncertain write stopped the request. |

`--python-change` exits 0 only for `CandidateReady`. Ctrl-C exits 130 in one-shot mode. Ordinary `--ask` keeps its original answer-based exit code; a turn that edited Python also shows the evidence line. `/status` rechecks current results against the visible Python files and the test recipe without running code or contacting a model. A detected mismatch invalidates that result for the rest of the request. `/journal` retains the decision made at the time of the answer. A new request starts without test evidence.

The local receipt contains the snapshot SHA-256, reviewed recipe digest, exit code and count when recognized. The snapshot covers sorted relative paths, file modes and contents for the visible `.py` files. The sandbox gets copies of their contents with ordinary temporary-file permissions. Extra output, warnings, skips or an unfamiliar report layout can leave the count unconfirmed. In Python change mode the snapshot must also match across the sequence of reviewed edits and the final test. If another writer changes a dependency, start a fresh request. Project tests can misrepresent success. No `Accepted` decision is issued.

**What the recipe identifies.** The approval display shows the local recipe digest. Private grading shows both recipe digests. Each digest includes its purpose, sandbox arguments (with a placeholder for the temporary directory), time and output limits, and the SHA-256 of Bubblewrap, `prlimit` and the selected Python executable. Replacing a binary with different bytes at the same path changes the digest. OpenRattle checks these inputs again after saving the start record and checks the approval deadline before launching. If a tool changes or cannot be identified, inspect the installation before approving another run. [Execution limits](#execution-limits) still apply.

**After upgrading:** earlier receipts that covered only arguments and limits remain readable in `/journal`. They cannot qualify a checkpoint for grading or a partial repair for retry. Inspect `/candidate` and preserve any work you need before discarding it and starting a fresh stage. An existing promotion can still be rolled back with the usual file checks and separate approval.

### Map and plan Python changes

For a disposable Python project where `label.py` imports `core.py`, try these local commands:

```text
/map
/map normalize
/plan label.py core.py
/stage-plan Preserve case in normalize and update the empty label. Run the tests.
/plan
/candidate
```

`/map` shows top-level functions and classes plus recognized local imports. `/map NAME` lists scopes referencing that spelling, with the scope's starting line and a binding label. It also lists matching top-level definitions. For example, given `from core import normalize as clean`, try `/map normalize` or `/map clean` to see the import, the definition in `core.py` and later lines using `clean`. The scope list can be empty when callers use only the alias.

Locations are advisory. The map reads syntax and symbol tables without importing project code. It links top-level `from` imports to visible definitions, including those in `__init__.py`. For example, in `pkg/ui/view.py`, `from ..core import normalize as clean` looks for `normalize` in `pkg/core.py` or `pkg/core/__init__.py`. Relative imports cannot go above the visible package root.

If both files exist, `/map NAME` can still show definitions, referencing scopes and unrelated links. The import graph and plan refuse duplicate module paths. Competing bindings, a child module with the same name as a package member, private-name mangling or an import from the same file before the definition can suppress a link. Use literal search for unresolved names. The map cannot establish runtime namespace-package resolution, re-exports, same-line uses, attributes or dynamic imports.

The map rechecks the visible Python snapshot before returning. Files over 8,192 tokens, files with bare carriage returns and parse failures are marked unparsed and excluded from plans. The output body is capped at 16,384 characters and truncates at a line boundary with a notice. A map lookup cannot replace the full read required before editing.

Select 1–32 distinct existing, parsed, editable Python files with `/plan FILE.py ...`. Quote paths containing spaces. The checklist orders dependencies within that selection. A cycle or ambiguous module mapping blocks automatic ordering. `/plan` without arguments switches to read-only mode and refreshes any selection, using a retained candidate when available. Use `/build` before requesting edits, staging or repair. A check mark means a net private change, with testing and acceptance shown separately. `/clear` and switching chats drop the selection. Neither selecting files nor refreshing calls the model, supplies an edit snapshot or approves anything.

`/stage-plan TASK` refreshes the order and restricts **edits** to those files. The model receives the selected paths and suggested order. Other visible files remain readable. The order is advisory; check the diff for completeness. Staging requires the usual test tools, no pending operation or saved candidate and at least `2 × files + 2` slots for a finite request (one read and edit per file, a test and room to answer). Additional inspection costs more. Every change and test still needs approval. Use the [separate review](#stage-and-review-python-changes) to decide whether to promote the result.

### Stage and review Python changes

Use a fresh build and a separate disposable project. Staging clears chat and the read cache. It leaves the ordinary undo stack alone.

1. Run `/stage-python Fix the upper bound in bounds.py` or `./openrattle --workspace /path/to/sample --stage-python "Fix the upper bound in bounds.py"`. Review each private edit and test. The one-shot default is 24 attempts; exit 0 means `CandidateReady`. Project files stay unchanged.
2. Inspect `/candidate` for the combined diff. You can reopen the project after a restart. The checkpoint needs its original project snapshot, staging receipt and test recipe for review. An interrupted stage can leave an inspectable diff without a valid test result.
3. Prepare independent checks in a user-owned, single-link **0600 JSON file outside the project**. Use the exact task string and list all and only the paths with net changes. For example, if `bounds.py` defines `clamp(x, low, high)`:

   ```json
   {
     "schema": "openrattle/python-checks-v1",
     "task": "Fix the upper bound in bounds.py",
     "paths": ["bounds.py"],
     "cases": [
       {"module":"bounds","function":"clamp","args":[8,0,5],"expected":5},
       {"module":"bounds","function":"clamp","args":[-2,0,5],"expected":0}
     ]
   }
   ```

4. Run `/review-python /absolute/path/to/checks.json`. The first approval runs 1–64 calls to public functions in visible top-level modules on an isolated copy. Use positional arguments, integers, strings, booleans, null and lists. The child sees the inputs. Expected values stay on the host, which compares the entire output to the expected Python representation. The model receives no grading results. Changed inputs or recipes during grading block the review. With current inputs a mismatch or nonzero exit gives `VerificationFailed`. A new review reruns the checks.
5. On a match, inspect the whole diff and decide whether to apply it. **Only a separate approval and a matching final snapshot give `Accepted`.** This decision covers the supplied examples. Project code could imitate the output, and the check cannot establish general correctness. The review refuses common Python test paths, including `test*.py`, `*_test.py`, `conftest.py` and `test/` or `tests/` directories. In this session `/status` rechecks the plan, both recipes and the relevant snapshot: the private candidate for a failed grade or the project for a promotion. A detected change expires the live label. `/journal` replays retained grading and promotion decisions as historical observations.

Writes proceed one file at a time in path order. After interruption, use `/recover` to inspect the observed prefix. It never finishes the write for you. `/rollback-candidate` offers a fresh review of the reverse diff for a retained promotion or partial write. It refuses conflicting versions. Keep backups and avoid concurrent writers.

**Private storage:** `candidate.json` holds original and proposed file contents and modes, up to 512 paths and 512 KiB total including JSON overhead. Keep it private. Only one checkpoint fits per project. `/discard-candidate` requires confirmation and removes this rollback source without touching the project. Journal eviction can also remove the evidence required for review or rollback. After promotion or rollback, start a fresh stage before promoting again.

### Repair a failing Python test

With a fresh build, put **one failing regression test and at least one passing test** in the project's discoverable `unittest` suite. Run `/repair-python Fix the upper bound in bounds.py` in either interactive interface. Review the original test request first. The model receives the public failure report only after the original run qualifies. Errors, skips, ambiguous reports, multiple failures or a clean original suite stop the request before inference.

The writer works on a new [private candidate](#stage-and-review-python-changes). The usual test paths are read-only in this mode. The original run, reads, edits, refusals and candidate tests share the same tool budget. For example, launch with `--budget 12` to limit the entire turn to 12 tool attempts. An uncapped turn still permits at most two repairs following the first tested change. Several edits can precede one test. Each test must end its batch so the model can see the result before proposing another change.

On a new, current assertion failure, the controller names the failing checks, the original target, the snapshot and remaining attempts. A repeated failed snapshot, changed count, unavailable result, exhausted repair allowance or insufficient budget to edit, test and request an answer stops the loop. A repair requires the same reviewed test recipe as its original run. A different recipe cannot earn a pass or a new partial fix, even with the same test count. Ordinary staging can use a freshly approved retest. The model can also finish early. Check `/status` for the actual decision. If a later attempt lost a partial fix, `/status` can show the earlier diff and outstanding failures for this turn. `/candidate` shows the **latest** reviewed versions first and can also show a saved partial fix. Neither display grants acceptance.

After a pass, further edits stop the request. A repeat test on the unchanged candidate needs fresh approval and uses a remaining check within the four-run limit (original, solve and two follow-ups). A failed, declined or incomplete recheck invalidates the earlier pass.

This feedback uses the names and counts reported by the project. They can be misleading; equal counts alone cannot establish test identity. Finish with `/review-python` using a separate plan that checks the original target, previously working cases and additional examples. Keep those inputs out of the request and project. No repair automatically grants acceptance or restarts an interrupted request.

### Retry a saved partial fix

When the original test stops appearing among the reported failures, OpenRattle keeps the reviewed version with the fewest remaining failures, preferring the first on ties. This is a heuristic based on untrusted public output. The saved version still failed a test. It shares `candidate.json` and its 512 KiB limit with the latest changes. Only differing file text needs an extra copy. A new edit that would exceed the limit is refused. `/discard-candidate` removes both versions after confirmation. Keep this file private. Older builds cannot read the new `candidate-v2` checkpoints; current builds still open `candidate-v1`.

1. Reopen the original workspace and run `/candidate`. If `/journal` reports an unresolved effect, inspect it and use `/recover` first. Recovery only records which checkpoint was observed.
2. Run `/retry-repair Fix the upper bound in bounds.py` using the **exact original task**. This starts a new request with the current session's tool budget. It needs the original project snapshot, test recipe and retained history of the failed check and latest stage. Missing history, a successful test exit in either stage, readiness or an earlier project write prevents reuse.
3. Review the original test run. If it qualifies, inspect the latest diff and saved partial diff. Approving the restore replaces the latest **private** candidate. Declining leaves it intact. Project files stay unchanged. The next test of the restored version needs its own approval. Declining that test leaves the restored version in place for inspection. No previous grade, permit or answer carries over.
4. Those three steps consume three tool attempts. The restored version counts as the first proposal. A fresh qualifying failure allows up to two further repairs in this request, subject to remaining budget. Only the new request and its fresh public results go into the repair prompt, along with the usual system instructions and project notes. The model can read the restored files. A new `CandidateReady` still requires a separate `/review-python` review for acceptance.

### Execution journal and recovery

`/journal` shows the latest recorded request, shortened local operation IDs, phases, edited paths and test observations. The label is **historical**. On opening a project and on `/check`, OpenRattle reconstructs the decision for each retained, complete, answered Python change and checks it with the native gate. Replay uses recorded facts without reading project files, running tests or contacting a provider. A truncated history is marked incomplete. Use `/status` in the original session to check current evidence.

Each edit, undo and test has a new execution ID, even if the provider reuses a call ID. A proposal has a five-minute window to start, including review and system suspension. Its permit covers the workspace, request, scope, execution, tool, arguments and reviewed inputs. A late result from the same running operation can still be recorded. A restart never restores permission.

If a write or test started without a recorded result, new requests and writes stop, including after restart. `--check` exits 1. In the original project:

1. Inspect `/journal` and the affected files. If saving failed, restart OpenRattle first.
2. Run `/recover`. For writes it compares the current file (including mode or absence) with the two reviewed versions. If neither matches, investigate manually. Recovery stays blocked. For tests it offers to discard the unknown result.
3. Type `yes` to acknowledge the observation. This clears chat and read snapshots. No edit, undo or test is repeated. Start a new request for fresh evidence.

`journal.json` lives beside `project.json` under the same private directory lock. It stores up to 16 requests, up to 128 recent attempts per request and at most 512 KiB in total. These are retention limits. They do not cap an interactive turn. It includes edited paths, tool names, execution phases, result summaries, token counts when available and digests of prompts, provider IDs, arguments, files and test recipes. Keep it private. It omits raw chat, diffs and test logs. Atomic replacement, file and directory sync and a checksum help detect or survive interrupted saves. The record is local and unauthenticated. It cannot determine which process wrote a file, restore old bytes or guarantee exactly-once effects. Keep backups.

On turn exit the journal saves up to five [usage groups](#reading-model-usage) including provider time in microseconds. This covers handled interruptions. A crash before the final save can leave the turn without accounting. Reopening checks counts and batch bounds for consistency; it cannot reconstruct the order of every provider call or attest billing. Older `journal-v1` records remain readable with their original digests. **Older builds reject records containing the new `end.inference` field.** Back up private state before upgrading and resolve any pending operation in the build that recorded it.

### Files the agent can read but cannot change

OpenRattle keeps verification inputs read-only, even if you normally approve every diff. This covers `specs/`, `proofs/` and `negative-control/` directories, `*.antt`, `rattle.toml`, `antt-project.json`, `BUILD.bazel`, `MODULE.bazel` and `tools/check-specs.sh` at any depth, ignoring case. Create, replace and undo share the same check. Make intentional changes to these files yourself outside the agent. Hidden paths such as `.github/` remain inaccessible.

The Python workspace checks names relative to the project root. It cannot recognize every acceptance rule (for example, a contract embedded in source or an ordinary Python test). Keep independent graders outside the project. The older benchmark REPL has its own unrestricted shell and does not use this check.

### Local commands

| Command | Effect |
|---|---|
| `/plan` · `/build` | Plan permits the model to list, read and search only. Attempts to edit or test still cost budget. Build restores normal review. `--plan` selects Plan on startup. Human commands including `/undo` are independent. |
| `/todo TEXT` · `/done N` · `/tasks` | Manage up to 24 local checklist items for this run. They are never sent automatically or treated as evidence of success. |
| `/new` · `/sessions` · `/rename TITLE` · `/close` | Keep up to seven tabs in memory. Close requires confirmation. When switching tabs, only completed user messages and final answers return to the model; old tool results and read snapshots are cleared. The project, task list, activity summaries, mode and undo stack are shared. |
| `/theme` · `/sidebar` · `/details` | Change colors, sidebar visibility or tool excerpt visibility in the TUI. |
| `/changes` · `/undo` | Show the last 32 applied session edits or review reversing the latest. Undo refuses to overwrite new edits. This is an in-memory stack, separate from Git. |
| `/python-change TASK` | Request reviewed `.py` edits followed by a test run. See [Python change checks](#python-change-checks). |
| `/stage-python TASK` · `/candidate` | Stage privately or show the saved diff and its eligibility. [Staging guide](#stage-and-review-python-changes). |
| `/map [NAME]` · `/plan [FILE.py ...]` · `/stage-plan TASK` | [Inspect Python references and imports, refresh a checklist and restrict a staged change to selected files](#map-and-plan-python-changes). |
| `/repair-python TASK` | [Reproduce one failure](#repair-a-failing-python-test) and allow up to two targeted repairs on a new private candidate. |
| `/retry-repair TASK` | [Review a saved partial fix](#retry-a-saved-partial-fix) and recheck it in a fresh repair request. |
| `/review-python /absolute/path` | Run developer-supplied checks and separately review the whole diff for promotion. |
| `/rollback-candidate` · `/discard-candidate` | Review restoring promoted files or removing the private checkpoint. |
| `/journal` · `/recover` | Inspect the latest request or acknowledge an unknown outcome in the original project. [Recovery procedure](#execution-journal-and-recovery). |
| `/check` | Recheck the project library offline. Also available as `./openrattle --check --workspace /path/to/sample`. |
| `/tools` | List the five workspace tools. Check availability of the local test executables. This does not test whether user namespaces work. |
| `/status` | Show the last stop reason, requests, attempts, edits, tests, [usage by phase](#reading-model-usage) and elapsed time including review. Output tok/s divides total output tokens by time inside provider calls, including network and prompt processing. It excludes tools and human review. |
| `/guard` · `/guard enable` · `/guard reset` | Inspect the read policy, review a tested earlier pause, or return to four rounds. |
| `/remember Use short functions` · `/memory` · `/forget 2` | Store a note, list numbered notes or delete one. `/forget` removes all notes. Both deletion commands require confirmation and clear chat. Notes go to subsequent requests for this project, including after a model change. |
| `/ponytail` · `/ponytail on` · `/ponytail off` | Inspect or toggle compact coding guidance for this session. `--ponytail` starts with it enabled. It asks for the smallest complete fix, preserving validation and tests. Automatic use awaits the quality comparison. |
| `/skills` · `/use ecc/verification-loop Check this change` | List bundled and project prompts, then use one with a task. The 11 bundled ECC adaptations ship as text and load on request. No scripts or hooks are installed. |
| `/skill review Check the change for missing tests` | Save a reusable prompt. `/use review [TASK]` sends it, `/drop review` removes it. Up to 12 notes and 12 project skills of 512 characters each. Bundled skills use a separate namespace. |
| `/clear` · `/quit` | Clear chat, read snapshots and the current plan selection, or exit. |

Only human input is parsed for these commands. A prompt sent via `/use` remains part of the chat until cleared. After an edit conflict followed by a reviewed replacement in the same request, the agent can save `refresh-edit`. At the end of an answered turn, a current `CandidateReady` result can save `edit-test`. These are fixed prompt templates selected by observed events. They never overwrite an existing skill, carry no project text, run only on `/use`, and grant no permissions. Test output can be misleading; inspect it.

## What the agent learns and checks

1. Before the first model request, the terminal loads the project's bounded case library, exercises the native gate on built-in controls, and replays the stored decisions and nearby alternatives. The bundle also checks the AnTT dispatch model for saved dispatch cases. A damaged record, missing gate, checker failure or decision mismatch stops the operation. The terminal requires the exact expected ASCII verdicts, each ending in a single LF. A truncated reply or a different line separator stops the operation too.
2. Each live batch passes through `Loop::attempt` in Rattle with a cap of 64 or the remaining finite allowance, whichever is smaller. Admitted IDs stay reserved through the batch decision, including for proposals later denied by review. Calls are decided **before** workspace effects. Python independently recomputes verdicts and refuses disagreement. A `run` verdict only admits a request to argument validation and review. The workspace agent has no shell tool or conventional bypass.
3. For the first pending-ID collision, empty ID or cut in **each batch**, the terminal saves the prefix through the difference using `openrattle/dispatch-v1`. IDs become local numbers and names become registration bits. Replay uses dummy tools. A fresh-ID or increased-budget example must also pass. Checks run locally on capture and restart. Repeated records are deduplicated. Unknown tools alone agree with the registry-only comparison and generate no case. There is no inference about whether two commands have the same meaning.
4. File conflicts record only whether approval had already been given. Replay checks rejection and an approved, unchanged example. The Rattle contract checks the boolean authorization predicate. Python compares the bytes and mode and applies the file operation.
5. A read-only round is a successful batch of `read`, `search` or `list` calls. An identical ordered batch of tools, paths, queries and outputs increments the streak, ignoring request IDs. A changed result or any other operation resets it. Paths and outputs for this comparison stay in memory. Four identical rounds pause the request. The candidate is **one prewritten rule**: pause at three. The agent remembers the longest streak per answered turn as a set of counts. If a prior answer needed three rounds, the candidate would have interrupted it and is withheld. Otherwise it must pass replay and human approval. Both rules preserve double-checks. Answered means the model returned text; task success is unknown.

The case library and project settings are in `$XDG_STATE_HOME/openrattle/<project hash>/project.json` (default `~/.local/state`). The key is SHA-256 of the resolved project path. Directories require mode 0700 and the file is written as 0600. One session at a time owns the directory lock. Moving the project starts a separate history. The record includes user notes and saved skills: **keep it private**. Automatic cases omit prompts, original IDs, arguments, tool names, file paths, contents and results; batch structure, equality, registration, reason and budget remain. There is a 128-case limit and a 512 KiB file limit. At capacity a new case stops the batch. To archive or reset, close the agent and move the project record to private storage. Archived cases cease to protect future sessions. The library is local data, not authenticated evidence.

## Execution limits

- An uncapped turn pauses after four consecutive tool rounds without a successful read, list, search, applied edit or completed test run. A failed test process still counts as a completed run. This check is separate from the repeated-read policy and cannot catch every unproductive loop.
- Use trusted, disposable projects. Hidden components, traversal, symlinks, hard-linked files, special files and selected sensitive filenames are excluded. These exclusions do not detect all secrets. Reads and listings have no separate approval. The app installation and state must be separate from the project.
- Each reviewed edit is an immutable single-file proposal. A file that changed since reading or during approval requires a new proposal. Creation uses a no-clobber link; replacements use a same-directory temporary file and atomic rename. The final comparison and rename/unlink are separate operations. Hostile concurrent writers, directory moves, mounts, ACLs, extended attributes and power-loss consistency across files remain outside the guarantee. Avoid concurrent editing and inspect the resulting diff. Undo lasts only for the session.
- Tests require `/usr/bin/bwrap`, `/usr/bin/prlimit`, `/usr/bin/python3`, the supported Linux library layout and user namespaces. A trusted installation can also supply a distro build at `runtime/bwrap` when `/usr/bin/bwrap` is absent. The portable archive leaves Bubblewrap to the host. If unavailable, the test tool fails; there is no host execution fallback. The fixed recipe is `/usr/bin/python3 -I -B -S -m unittest discover -s .` in `/work`. Only the copied Python sources (up to 512 files, 4 MiB, 128 visited directories) and selected system paths are visible. No project data files, dependencies from virtual environments or host network. The runner clears the environment, caps output at 16 KiB, applies process resource limits and stops after 15 seconds. A zero exit can mean no tests ran. Isolation has not been independently audited.
- Each reviewed executable must resolve to a readable, executable regular file between 1 byte and 64 MiB. This bounds hashing work. The [identity checks](../tests/test_recipe_identity.py) detect observed changes. They cannot authenticate the initial installation, pin shared libraries or the Python standard library, or exclude a change between the last check and the OS resolving a path at launch. Keep the runtime and its directories under trusted control.
- Each provider has a 60-second socket timeout, 512 KiB response limit and 2 MiB request limit. Chat Completions requires a single choice ending in `stop` or `tool_calls`. Responses requires a completed response with supported assistant text or function calls; reasoning items are discarded. Messages accepts text and client `tool_use` blocks ending in `end_turn` or `tool_use` as applicable. Truncated replies and unsupported blocks stop the turn. Astra requires a single JSON object containing an answer or a batch of calls. The agent repairs invalid and duplicate IDs only in the outgoing transcript after dispatch. Inference still costs whatever the chosen provider charges.
- The native worker, terminal, provider, projection, snapshot comparison and external effects are unproved boundaries. AnTT checks statements about the dispatch model. No check establishes generated code correctness, task success or token savings.

## From source

After setting up the pinned Rattle source and compiler as described in the repository README:

```sh
bazel build //:gate
./openrattle --demo
```

A checkout always requires the native gate. Set `ANTTPATH` to the absolute path of the trusted pinned checker to also check new and saved dispatch cases. Without it, the checkout visibly reports native replay only. The packaged build uses its own checker. The checker source stamp is checked; a version string cannot authenticate an executable. Trust the source of the bundle and verify an independently supplied archive digest before launching. `sha256sum -c SHA256SUMS` checks extracted files against the enclosed manifest.

For local packaging, build the pinned AnTT release checker first (the specs gate documents the command). With its Cargo sources available, `python3 -IB tools/package-agent.py OpenRattle-linux-x86_64.pyz` assembles the offline installer and prints its SHA-256 digest. Supply a new `.tar.gz` path for the portable archive. The packager uses an explicit application file list, copies the runtime, checker library and notices, then runs the staged demo. Neither format needs project state, pilot traces, provider registration or API keys.

## OpenCode credits

Thanks to the [OpenCode contributors](https://github.com/anomalyco/opencode/tree/f6527bae1a0857affbbff321d37c53ceb2ff60b2/packages/tui/src). Copyright (c) 2025 opencode. The unchanged [MIT license](../notices/opencode/LICENSE) ships with the source and both installers.

The Python `curses` implementation adapts the following from the pinned `packages/tui/src` tree:

- `component/dialog-config.tsx`, `component/dialog-theme-list.tsx`, `component/command-palette.tsx` and `ui/dialog-select.tsx`: grouped settings, value cycling, theme previews, title-first filtering and navigation.
- `context/session-tabs-model.ts` and `feature-plugins/prompt/footer.tsx`: tab order, active-tab overflow and adaptive shortcut hints.
- `theme/assets/{opencode,catppuccin,gruvbox,nord,solarized,tokyonight}.json`: eight color roles per dark and light variant, mapped to xterm colors.

OpenRattle owns its session, tools, approval flow, preferences and replay policy. It has no official affiliation with OpenCode.
