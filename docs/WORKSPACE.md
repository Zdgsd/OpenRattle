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

On an interactive terminal with `curses` and cursor positioning, OpenRattle opens the full-screen interface automatically. `--tui` requires this mode; `--plain` keeps the line prompt and normal scrollback. Pipes, `--check`, `--demo` and `--ask` use plain output. Use a UTF-8 terminal at least 48 columns wide and 12 rows high. `NO_COLOR` disables the color accents.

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

For direct function tools, use a Chat Completions endpoint or specify the full Responses endpoint. For example:

```sh
openrattle /path/to/sample --url http://127.0.0.1:8080 --model your-model --stream
openrattle /path/to/sample --url https://example.org/v1/responses --model your-model
openrattle /path/to/sample --astra --ask "Find the function that builds the greeting."
```

You can also set `OPENRATTLE_URL`, `OPENRATTLE_MODEL` and, when required, `OPENRATTLE_KEY` in the launching environment. A host or `/v1` base selects Chat Completions. A path ending in `/responses` selects Responses with `store: false`. HTTP is limited to loopback; remote endpoints require HTTPS. Redirects are refused. Choose an endpoint you trust: **the model can request visible files and receives tool results, test output and saved project notes**. The terminal makes no separate learning or telemetry requests.

The direct default is `qwythos-35b` at `http://127.0.0.1:8080`. Supply comma-separated model IDs in `OPENRATTLE_MODELS` to add choices at the configured endpoint. `/model ID` selects a direct model. `--stream` opts into single-choice Chat Completions SSE. Only provisional text appears while receiving events. Tools wait for the final reason, `[DONE]`, structured parsing and dispatch. Astra and Responses return complete replies. Esc discards a pending reply and asks the active socket to shut down; DNS and connection setup can take longer to finish. The provider may still process or bill a request it already received.

`--ask` sends one task and exits. Use it for non-sensitive prompts: arguments may be visible in process listings and shell history. Exit 0 means the model answered. Inspect the results to judge correctness. A failed model request clears chat and read snapshots. During an interactive session, review `/changes` and use `/undo` as needed before retrying. The terminal does not automatically resend the request.

Start with a request such as `Read greeting.py, change the welcome text, and run the Python tests.` The model gets five tools:

| Tool | What happens |
|---|---|
| `list` | List a visible directory (`.` for the root), up to 256 entries. |
| `read` | Read a single UTF-8 text file up to 64 KiB. |
| `search` | Find literal text under a directory, up to 512 entries and 32 matching lines. Skips binary and oversized files. An edit still needs a full read of the existing file. |
| `edit` | After a read, propose a unique exact replacement. An empty original creates a file in an existing directory or fills a file read as empty. Review the diff. Only typing `yes` in a terminal approves that proposal. |
| `test` | Request approval to run Python `unittest` discovery in Bubblewrap on a read-only snapshot of visible `.py` files. The reviewed snapshot must still match before execution. |

Declining an edit or test stops the request. Piped input cannot approve either. Ctrl-C interrupts the foreground request; completed edits stay on disk. `--budget N` or `OPENRATTLE_BUDGET` sets the number of attempted calls **per request**, default 24, range 1–64. Every refusal costs an attempt. The first over-limit call and the rest of its batch are skipped. Budget exhaustion and a read pause stop the turn without another model request. Incomplete turns are omitted from chat history.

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
| `/check` | Recheck the project library offline. Also available as `./openrattle --check --workspace /path/to/sample`. |
| `/status` | Show the last outcome, model requests, tool attempts, edits, test runs, usage and elapsed time including review. If any model response lacks a positive token total, usage is unknown. The tested Astra connection returns text only. |
| `/guard` · `/guard enable` · `/guard reset` | Inspect the read policy, review a tested earlier pause, or return to four rounds. |
| `/remember Use short functions` · `/memory` · `/forget` | Store a note, inspect notes, or remove them and clear chat. Notes are included in subsequent requests for this project, including after a model change. |
| `/skill review Check the change for missing tests` | Save a reusable prompt. `/skills` lists them, `/use review [TASK]` sends one, `/drop review` removes one. Up to 12 notes and 12 skills of 512 characters each. |
| `/clear` · `/quit` | Clear chat and read snapshots, or exit. |

Only human input is parsed for these commands. After an edit conflict followed by a reviewed replacement in the same request, the agent can save `refresh-edit`. An edit followed by a zero exit and a positive `unittest` count can save `edit-test`. These are fixed prompt templates selected by observed events. They never overwrite an existing skill, carry no project text, run only on `/use`, and grant no permissions. Test output can be misleading; inspect it.

## What the agent learns and checks

1. Before the first model request, the terminal loads the project's bounded case library, exercises the native gate on built-in controls, and replays the stored decisions and nearby alternatives. The bundle also checks the AnTT dispatch model for saved dispatch cases. A damaged record, missing gate, checker failure or decision mismatch stops the operation.
2. Each live batch passes through `Loop::attempt` in Rattle with the remaining cap. Admitted IDs stay reserved through the batch decision, including for proposals later denied by review. Calls are decided **before** workspace effects. Python independently recomputes verdicts and refuses disagreement. A `run` verdict only admits a request to argument validation and review. The workspace agent has no shell tool or conventional bypass.
3. For the first pending-ID collision, empty ID or cut in **each batch**, the terminal saves the prefix through the difference using `openrattle/dispatch-v1`. IDs become local numbers and names become registration bits. Replay uses dummy tools. A fresh-ID or increased-budget example must also pass. Checks run locally on capture and restart. Repeated records are deduplicated. Unknown tools alone agree with the registry-only comparison and generate no case. There is no inference about whether two commands have the same meaning.
4. File conflicts record only whether approval had already been given. Replay checks rejection and an approved, unchanged example. The Rattle contract checks the boolean authorization predicate. Python compares the bytes and mode and applies the file operation.
5. A read-only round is a successful batch of `read`, `search` or `list` calls. An identical ordered batch of tools, paths, queries and outputs increments the streak, ignoring request IDs. A changed result or any other operation resets it. Paths and outputs for this comparison stay in memory. Four identical rounds pause the request. The candidate is **one prewritten rule**: pause at three. The agent remembers the longest streak per answered turn as a set of counts. If a prior answer needed three rounds, the candidate would have interrupted it and is withheld. Otherwise it must pass replay and human approval. Both rules preserve double-checks. Answered means the model returned text; task success is unknown.

The case library and project settings are in `$XDG_STATE_HOME/openrattle/<project hash>/project.json` (default `~/.local/state`). The key is SHA-256 of the resolved project path. Directories require mode 0700 and the file is written as 0600. One session at a time owns the directory lock. Moving the project starts a separate history. The record includes user notes and saved skills: **keep it private**. Automatic cases omit prompts, original IDs, arguments, tool names, file paths, contents and results; batch structure, equality, registration, reason and budget remain. There is a 128-case limit and a 512 KiB file limit. At capacity a new case stops the batch. To archive or reset, close the agent and move the project record to private storage. Archived cases cease to protect future sessions. The library is local data, not authenticated evidence.

## Execution limits

- Use trusted, disposable projects. Hidden components, traversal, symlinks, hard-linked files, special files and selected sensitive filenames are excluded. These exclusions do not detect all secrets. Reads and listings have no separate approval. The app installation and state must be separate from the project.
- Each reviewed edit is an immutable single-file proposal. A file that changed since reading or during approval requires a new proposal. Creation uses a no-clobber link; replacements use a same-directory temporary file and atomic rename. The final comparison and rename/unlink are separate operations. Hostile concurrent writers, directory moves, mounts, ACLs, extended attributes and crash recovery remain outside the guarantee. Avoid concurrent editing and inspect the resulting diff. Undo lasts only for the session.
- Tests require `/usr/bin/bwrap`, `/usr/bin/prlimit`, `/usr/bin/python3`, the supported Linux library layout and user namespaces. A trusted installation can also supply a distro build at `runtime/bwrap` when `/usr/bin/bwrap` is absent. The portable archive leaves Bubblewrap to the host. If unavailable, the test tool fails; there is no host execution fallback. The fixed recipe is `/usr/bin/python3 -I -B -S -m unittest discover -s .` in `/work`. Only the copied Python sources (up to 512 files, 4 MiB, 128 visited directories) and selected system paths are visible. No project data files, dependencies from virtual environments or host network. The runner clears the environment, caps output at 16 KiB, applies process resource limits and stops after 15 seconds. A zero exit can mean no tests ran. Isolation has not been independently audited.
- Each provider has a 60-second socket timeout, 512 KiB response limit and 2 MiB request limit. Chat Completions requires a single choice ending in `stop` or `tool_calls`. Responses requires a completed response with supported assistant text or function calls; reasoning items are discarded. Astra requires a single JSON object containing an answer or a batch of calls. The agent repairs invalid and duplicate IDs only in the outgoing transcript after dispatch. Inference still costs whatever the chosen provider charges.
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
