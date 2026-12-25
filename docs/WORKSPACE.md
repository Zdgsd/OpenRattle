# OpenRattle workspace agent

Try the agent without an account. From the extracted Linux x86-64 directory (or a built checkout), run:

```sh
./openrattle --demo
```

The demo creates a temporary project. A scripted model repeats an ID, requests an edit while someone else changes the file, then gets stuck reading. Approvals are simulated **only in the demo**. Watch the original proposal fail, the corrected one preserve the other edit, and a new session replay the cases. The demo needs no network and removes its files on exit.

## Work on a project

Use a **separate, disposable project** with no sensitive data. The terminal needs Python 3.10+, glibc Linux x86-64 and a model that supports non-streaming Chat Completions with function tools. The bundle includes the Rattle decision binary, AnTT checker and its library. No pip packages, compiler or model are needed to replay cases.

```sh
./openrattle --workspace /path/to/sample --url http://127.0.0.1:8080 --model your-model
```

You can also set `OPENRATTLE_URL`, `OPENRATTLE_MODEL` and, when required, `OPENRATTLE_KEY` in the launching environment. The URL may be a host (uses `/v1/chat/completions`), an API base ending in `/v1`, or a full chat endpoint. HTTP is limited to loopback; remote endpoints require HTTPS. Redirects are refused. Choose an endpoint you trust: **the model can request visible files and receives tool results, test output and saved project notes**. The terminal makes no separate learning or telemetry requests.

Start with a request such as `Read greeting.py, change the welcome text, and run the Python tests.` The model gets four tools:

| Tool | What happens |
|---|---|
| `list` | List a visible directory (`.` for the root), up to 256 entries. |
| `read` | Read a single UTF-8 text file up to 64 KiB. |
| `edit` | After a read, propose a unique exact replacement. An empty original creates a file in an existing directory or fills a file read as empty. Review the diff. Only typing `yes` in a terminal approves that proposal. |
| `test` | Request approval to run Python `unittest` discovery in Bubblewrap on a read-only snapshot of visible `.py` files. The reviewed snapshot must still match before execution. |

Declining an edit or test stops the request. Piped input cannot approve either. Ctrl-C interrupts the foreground request; completed edits stay on disk. `--budget N` or `OPENRATTLE_BUDGET` sets the number of attempted calls **per request**, default 24, range 1–64. Every refusal costs an attempt. The first over-limit call and the rest of its batch are skipped. Budget exhaustion and a read pause stop the turn without another model request. Incomplete turns are omitted from chat history.

### Files the agent can read but cannot change

OpenRattle keeps verification inputs read-only, even if you normally approve every diff. This covers `specs/`, `proofs/` and `negative-control/` directories, `*.antt`, `rattle.toml`, `antt-project.json`, `BUILD.bazel`, `MODULE.bazel` and `tools/check-specs.sh` at any depth, ignoring case. Create, replace and undo share the same check. Make intentional changes to these files yourself outside the agent. Hidden paths such as `.github/` remain inaccessible.

The Python workspace checks names relative to the project root. It cannot recognize every acceptance rule (for example, a contract embedded in source or an ordinary Python test). Keep independent graders outside the project. The older benchmark REPL has its own unrestricted shell and does not use this check.

### Local commands

| Command | Effect |
|---|---|
| `/changes` · `/undo` | Show the last 32 applied session edits or review reversing the latest. Undo refuses to overwrite new edits. This is an in-memory stack, separate from Git. |
| `/check` | Recheck the project library offline. Also available as `./openrattle --check --workspace /path/to/sample`. |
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
5. A read-only round is a successful batch of `read` and/or `list`. An identical ordered batch of paths and outputs increments the streak, ignoring request IDs. A changed result or any other operation resets it. Paths and outputs for this comparison stay in memory. Four identical rounds pause the request. The candidate is **one prewritten rule**: pause at three. The agent remembers the longest streak per answered turn as a set of counts. If a prior answer needed three rounds, the candidate would have interrupted it and is withheld. Otherwise it must pass replay and human approval. Both rules preserve double-checks. Answered means the model returned text; task success is unknown.

The case library and project settings are in `$XDG_STATE_HOME/openrattle/<project hash>/project.json` (default `~/.local/state`). The key is SHA-256 of the resolved project path. Directories require mode 0700 and the file is written as 0600. One session at a time owns the directory lock. Moving the project starts a separate history. The record includes user notes and saved skills: **keep it private**. Automatic cases omit prompts, original IDs, arguments, tool names, file paths, contents and results; batch structure, equality, registration, reason and budget remain. There is a 128-case limit and a 512 KiB file limit. At capacity a new case stops the batch. To archive or reset, close the agent and move the project record to private storage. Archived cases cease to protect future sessions. The library is local data, not authenticated evidence.

## Execution limits

- Use trusted, disposable projects. Hidden components, traversal, symlinks, hard-linked files, special files and selected sensitive filenames are excluded. These exclusions do not detect all secrets. Reads and listings have no separate approval. The app installation and state must be separate from the project.
- Each reviewed edit is an immutable single-file proposal. A file that changed since reading or during approval requires a new proposal. Creation uses a no-clobber link; replacements use a same-directory temporary file and atomic rename. The final comparison and rename/unlink are separate operations. Hostile concurrent writers, directory moves, mounts, ACLs, extended attributes and crash recovery remain outside the guarantee. Avoid concurrent editing and inspect the resulting diff. Undo lasts only for the session.
- Tests require `/usr/bin/bwrap`, `/usr/bin/prlimit`, `/usr/bin/python3`, the supported Linux library layout and user namespaces. A trusted installation can also supply a distro build at `runtime/bwrap` when `/usr/bin/bwrap` is absent. The portable archive leaves Bubblewrap to the host. If unavailable, the test tool fails; there is no host execution fallback. The fixed recipe is `/usr/bin/python3 -I -B -S -m unittest discover -s .` in `/work`. Only the copied Python sources (up to 512 files, 4 MiB, 128 visited directories) and selected system paths are visible. No project data files, dependencies from virtual environments or host network. The runner clears the environment, caps output at 16 KiB, applies process resource limits and stops after 15 seconds. A zero exit can mean no tests ran. Isolation has not been independently audited.
- The provider has a 60-second socket timeout, 512 KiB response limit and 2 MiB request limit. It supports one complete choice with `stop` or `tool_calls`. The agent repairs invalid and duplicate IDs only in the outgoing transcript after dispatch. Inference still costs whatever the chosen provider charges.
- The native worker, terminal, provider, projection, snapshot comparison and external effects are unproved boundaries. AnTT checks statements about the dispatch model. No check establishes generated code correctness, task success or token savings.

## From source

After setting up the pinned Rattle source and compiler as described in the repository README:

```sh
bazel build //:gate
./openrattle --demo
```

A checkout always requires the native gate. Set `ANTTPATH` to the absolute path of the trusted pinned checker to also check new and saved dispatch cases. Without it, the checkout visibly reports native replay only. The packaged build uses its own checker. The checker source stamp is checked; a version string cannot authenticate an executable. Trust the source of the bundle and verify an independently supplied archive digest before launching. `sha256sum -c SHA256SUMS` checks extracted files against the enclosed manifest.

For local packaging, build the pinned AnTT release checker first (the specs gate documents the command). With its Cargo sources available, `python3 tools/package-agent.py /path/to/new.tar.gz` copies the runtime, checker library and notices, then runs the staged demo before writing the archive. The archive contains no pilot traces, configured provider, API key, user state or mutable package installer.
