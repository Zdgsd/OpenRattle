# Terminal and installer checks

December 26, 2026 · Linux x86-64 · Python 3.10.12. The starting point was `bf82485`. Runtime and installer changes through `40e95b3` leave the Rattle sources, contracts, AnTT specifications and frozen benchmark data unchanged. These are local engineering checks. No conclusion about model accuracy or formal correctness of the terminal follows from them.

## Regression coverage

| Behavior | Before | After |
|---|---|---|
| Install and reinstall, protected launchers, assisted setup, tour, model selection, Plan, palette, Markdown and streaming | `073ccfc`: six failures and three errors in the initial run; a separate streaming test lacked the parser | `f0bc9dc`: 51 workspace tests passed |
| Visible path completion, model credential separation, in-memory chats, interrupted usage and short reviews | `f733500`: three failures and two errors; the short review had 38 intervening rows to its prompt | `97a9524`: 57 tests passed; the interrupted-provider fixture supplies its display host |
| Active socket cancellation and explicit package inputs | `7e6581d`: missing cancellation and application file list incomplete | `40e95b3`: 59 tests passed, no skips; `openrattle_cli` statement coverage 87% |

The tests use disposable projects. `tests/test_install.py` exercises local staging without downloads. `tests/test_providers.py` uses loopback fixtures. `tests/test_tui.py` uses a window fixture and an actual pseudo-terminal for interruption and terminal restoration. The host supplied a trusted Ubuntu Bubblewrap binary for `tests/test_agent.py`. Set `OPENRATTLE_TEST_BWRAP` to that binary's absolute path before running the suite.

```sh
uvx --offline coverage run --source=openrattle_cli -m unittest discover -s tests
uvx --offline coverage report --fail-under=80
uvx --offline pyright openrattle_cli tests install.py tools/package-agent.py
uvx --offline ruff check openrattle_cli tests install.py tools/package-agent.py
```

Coverage.py 7.10.7 reported 87%. Pyright 1.1.408 reported zero errors and warnings. Ruff 0.14.10 passed. The coverage percentage covers the Python application; installer subprocesses and native programs are separate.

## Installation and terminal exercises

- A direct build initially failed at `build/rattle`. The isolated preview compiler setup in [the local verification record](RESEARCH.md#local-verification-record) built `//:agent`, `//:gate` and `//:repl` with Bazel 9.3.1. `//:tool_loop_test` reported `14 passed, 0 failed`. The main specs gate admitted 17 declarations with zero rejections or holes and rejected both negative controls. The separate [replay checks](../benchmark/REPLAY.md#check-the-statements-independently) ran 22 tests, matched 234 native examples and admitted 244 declarations with zero rejections or holes.
- `./install.py` ran in a clean local clone with an empty home, `/usr/bin:/bin` path and public dependency downloads. The gate SHA-256 matched the development build (`638f1b0c62137067dfa9587ad1294940c4e4561da112305cb077e798c1d3c736`). After moving the checkout, the installed `--doctor` and `--demo` still passed. The alternative full compiler bootstrap was not repeated.
- `python3 -IB tools/package-agent.py OpenRattle-linux-x86_64.pyz` built the offline installer. `python3 -I OpenRattle-linux-x86_64.pyz`, a second install, `sha256sum -c SHA256SUMS` in the installed directory and `openrattle --doctor` passed in a separate home with a space in its name. The portable build left Bubblewrap to the host and correctly reported it missing. A private local upgrade retained a previously checked Ubuntu Bubblewrap binary and notices and kept the previous installation available.
- An installed, scripted seven-request HTTP terminal exercise checked multiline paste, rejection of queued and pasted approvals, edit, undo, resize, completion, Ctrl-C and clean exit. A loopback streaming exercise displayed partial text, closed the socket on Esc, withheld an edit from a truncated reply and displayed the next response's token total. The offline tour also passed project selection, command search, reviewed edit, chat switching, undo and cleanup.
- Live Astra through the stateless local adapter: the first model request sequence stopped before edit review, with no change to the fixture. The specific provider error was not captured. A separate `--ask` connectivity check succeeded. On a fresh terminal run, scripted input approved the expected red-to-blue change and the isolated test only after inspecting the displayed diff and snapshot. One test passed; the request took 33.8 seconds including review. Usage was unavailable. Reviewed undo restored the original bytes. Reopening showed `edit-test` and `/check` passed. This exercise used a disposable fixture and provides no reliability estimate.
- Gitleaks 8.30.1 detected no secrets in the reviewed diff, installer text or local installation. This is a pattern scan. The preview compiler, packaged executables, provider, terminal and OS remain trusted boundaries. No release was published as part of these checks.
