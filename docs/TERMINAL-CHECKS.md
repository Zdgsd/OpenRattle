# Terminal and installer checks

December 26–27, 2026 · Linux x86-64 · Python 3.10.12. The starting point was `bf82485`. Runtime and installer changes through `3603eab` leave the Rattle sources, contracts, AnTT specifications and frozen benchmark data unchanged. These are local engineering checks. No conclusion about model accuracy or formal correctness of the terminal follows from them.

## Regression coverage

| Behavior | Before | After |
|---|---|---|
| Install and reinstall, protected launchers, assisted setup, tour, model selection, Plan, palette, Markdown and streaming | `073ccfc`: six failures and three errors in the initial run; a separate streaming test lacked the parser | `f0bc9dc`: 51 workspace tests passed |
| Visible path completion, model credential separation, in-memory chats, interrupted usage and short reviews | `f733500`: three failures and two errors; the short review had 38 intervening rows to its prompt | `97a9524`: 57 tests passed; the interrupted-provider fixture supplies its display host |
| Active socket cancellation and explicit package inputs | `7e6581d`: missing cancellation and application file list incomplete | `40e95b3`: 59 tests passed, no skips; `openrattle_cli` statement coverage 87% |
| Settings, tabs, dashboard, diff viewer, task picker, transcript search, license in installed files | `65d1804`: four terminal failures, four errors and a missing installed notice | `6e99104`: 68 tests passed |
| Alternate terminal key sequences, draft preservation, tool outcomes and token split | `6645a59`: three failures; the mock read guard also needed to allow the second round | `79abd43`: 74 tests passed, including atomic write failure, mouse interaction and theme variants |
| Offline settings before a workspace opens | `8aa4a6c`: unrecognized `--settings`; `d6633b4`: `/settings` still treated as a project path | `6eae44b`: 76 tests passed, no skips, including the project chooser and rejection of piped settings input |
| Welcome screen at different terminal sizes | `6e47b68`: missing wing and divider; `e239314`: missing 80-column wordmark and a moving prompt during completion | `3603eab`: four welcome tests passed, 80 workspace tests passed with no skips |

The tests use disposable projects. `tests/test_install.py` exercises local staging without downloads. `tests/test_providers.py` uses loopback fixtures. `tests/test_tui.py` uses a window fixture and an actual pseudo-terminal for interruption and terminal restoration. The host supplied a trusted Ubuntu Bubblewrap binary for `tests/test_agent.py`. Set `OPENRATTLE_TEST_BWRAP` to that binary's absolute path before running the suite.

```sh
uvx --offline coverage run --source=openrattle_cli -m unittest discover -s tests
uvx --offline coverage report --fail-under=80
uvx --offline pyright openrattle_cli tests install.py tools/package-agent.py
uvx --offline ruff check openrattle_cli tests install.py tools/package-agent.py
```

Coverage.py reported 88% (2,709 statements, 313 missed) on the settings build. Pyright reported zero errors and warnings. Ruff passed. The coverage percentage covers the Python application; installer subprocesses and native programs are separate.

## Welcome screen · December 27

`python3 -B -m unittest discover -s tests -p test_tui.py -k test_wing` checked the divider and description, prompt position during completion, compact screens, project chooser and separation from approval. The full suite above reported 89% application coverage (2,746 statements, 313 missed). Pyright and Ruff passed.

The README shows a 110×28 xterm capture of the offline tour. Separate pseudo-terminal checks covered the chooser, workspace and tour at sizes from 48×12 to 110×28, including monochrome. The first scripts assumed a complete redraw of the chooser error and an unbroken line of warning text. After accounting for incremental updates and wrapping, both checks passed. The tour also passed the reviewed edit and undo exercise, including rejection of queued and pasted approvals. These checks used no live model.

## Settings build · December 27

- Compared the packaged OpenCode notice to the [upstream license](https://github.com/anomalyco/opencode/blob/f6527bae1a0857affbbff321d37c53ceb2ff60b2/LICENSE) byte for byte. Checked all 96 source colors in the six adapted palettes against the pinned theme assets. The conversion to 256 colors approximates the original colors.
- A fresh source install built the same native gate as the December 26 check below. The installed command passed `--doctor` and `sha256sum --strict -c SHA256SUMS` after moving the checkout. The offline `.pyz` passed installation and reinstallation under a separate empty home. All 23 allowlisted files, both native executables and the installer entry point matched the local inputs. Gitleaks reported no findings in the diff, commit messages, packaged text or installations.
- A real terminal exercise of the portable and locally upgraded commands checked `--settings`, theme and Markdown persistence, chooser retry, the tour, rejection of queued and pasted approvals, reviewed edit, split/unified diff inspection, 48×12 resize, dashboard, credits, tab drafts, reviewed undo and cleanup. The initial exercise script needed two corrections: passing a path containing spaces as an argument and matching the selected row’s description when curses rewrote only part of the row counter.
- A separate loopback HTTP fixture supplied four scripted model replies to the local installation. The script checked the displayed edit and test prompts before approval. One real Python test passed in Bubblewrap. The dashboard showed the three tool outcomes and the supplied totals (40 input, 8 output); reviewed undo restored the original bytes. No live model call was needed for this check. The earlier live Astra exercise below predates this settings build.
- The separate `python3 -B -m unittest discover -s benchmark -p 'test_*.py'` run with the [documented environment](../benchmark/REPLAY.md#check-the-statements-independently) passed 22 tests. This run included 234 native replay examples and a small AnTT fixture (12 declarations admitted, 0 rejected, 0 with holes). It did not rerun the full AnTT suites.

## Earlier installation and terminal exercises · December 26

- A direct build initially failed at `build/rattle`. The isolated preview compiler setup in [the local verification record](RESEARCH.md#local-verification-record) built `//:agent`, `//:gate` and `//:repl` with Bazel 9.3.1. `//:tool_loop_test` reported `14 passed, 0 failed`. The main specs gate admitted 17 declarations with zero rejections or holes and rejected both negative controls. The separate [replay checks](../benchmark/REPLAY.md#check-the-statements-independently) ran 22 tests, matched 234 native examples and admitted 244 declarations with zero rejections or holes.
- `./install.py` ran in a clean local clone with an empty home, `/usr/bin:/bin` path and public dependency downloads. The gate SHA-256 matched the development build (`638f1b0c62137067dfa9587ad1294940c4e4561da112305cb077e798c1d3c736`). After moving the checkout, the installed `--doctor` and `--demo` still passed. The alternative full compiler bootstrap was not repeated.
- `python3 -IB tools/package-agent.py OpenRattle-linux-x86_64.pyz` built the offline installer. `python3 -I OpenRattle-linux-x86_64.pyz`, a second install, `sha256sum -c SHA256SUMS` in the installed directory and `openrattle --doctor` passed in a separate home with a space in its name. The portable build left Bubblewrap to the host and correctly reported it missing. A private local upgrade retained a previously checked Ubuntu Bubblewrap binary and notices and kept the previous installation available.
- An installed, scripted seven-request HTTP terminal exercise checked multiline paste, rejection of queued and pasted approvals, edit, undo, resize, completion, Ctrl-C and clean exit. A loopback streaming exercise displayed partial text, closed the socket on Esc, withheld an edit from a truncated reply and displayed the next response's token total. The offline tour also passed project selection, command search, reviewed edit, chat switching, undo and cleanup.
- Live Astra through the stateless local adapter: the first model request sequence stopped before edit review, with no change to the fixture. The specific provider error was not captured. A separate `--ask` connectivity check succeeded. On a fresh terminal run, scripted input approved the expected red-to-blue change and the isolated test only after inspecting the displayed diff and snapshot. One test passed; the request took 33.8 seconds including review. Usage was unavailable. Reviewed undo restored the original bytes. Reopening showed `edit-test` and `/check` passed. This exercise used a disposable fixture and provides no reliability estimate.
- Gitleaks 8.30.1 detected no secrets in the reviewed diff, installer text or local installation. This is a pattern scan. The preview compiler, packaged executables, provider, terminal and OS remain trusted boundaries. No release was published as part of these checks.
