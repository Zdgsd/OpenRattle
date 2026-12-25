# Contributing to OpenRattle

OpenRattle is early research software. Contributions are welcome in code, AnTT models, test design, documentation, threat analysis and reproducibility work. A small, well-supported contribution is more useful than a broad rewrite.

## Before opening an issue

1. Read README.md for the current implementation and limitations.
2. Read ROADMAP.md to see which work is planned and what counts as complete.
3. Read STRATEGY.md for module boundaries and proof terminology.
4. Search existing issues and pull requests.

For a substantial change, open an issue first. For a typo or small isolated fix, a pull request is fine.

## Good ways to contribute

- Design the tool-loop transition table and edge-case matrix.
- Add tests for duplicate IDs, mismatched results, late results and budget exhaustion.
- Review whether each AnTT declaration corresponds to an actual Rattle property.
- Add negative controls that demonstrate a test or proof catches a weakened invariant.
- Make clean-checkout builds and AnTT checks reproducible.
- Review the threat model for shell, filesystem, provider and process boundaries.
- Improve developer setup and beginner documentation.

See the roadmap for the current priority order.

## Development rules

- Keep the control state machine pure. Network, process and filesystem effects belong behind explicit boundaries.
- Prefer one behavior or invariant per change.
- Do not add new shell capabilities before the permission and execution boundary has been designed.
- Do not execute user data or model-generated source during tests unless the test explicitly requires it and uses an isolated fixture.
- Never put API keys, tokens, private repository data or personal files into commits, logs, test fixtures or issue reports.
- Keep generated, vendored and binary artifacts out of commits unless the change specifically requires them.
- Preserve existing behavior unless the pull request explains why it changes.
- Update README, ROADMAP or STRATEGY when the implementation's status or trust boundary changes.

## Tests and proof evidence

Run the narrowest relevant test first, then the broader checks available in your environment.

The specs gate (AnTT checks plus negative controls) needs the pinned Rattle source first:

~~~sh
bash tools/setup-rattle-source.sh
ANTTPATH=<path-to-antt> bash tools/check-specs.sh
~~~

For the agent build in a workspace with the local Rattle and rattle-json dependencies configured:

~~~sh
bazel build //:agent //:gate //:repl
bazel test //:tool_loop_test --test_output=all
./openrattle --demo
python3 -m unittest discover -s tests -v
~~~

The workspace suite skips native tests without the gate. Set `OPENRATTLE_TEST_BWRAP` to a trusted absolute Bubblewrap path for the isolated Python fixture. Use the [workspace guide](docs/WORKSPACE.md) for the product entry point. `//:repl` is the earlier unrestricted shell experiment. See [local verification](docs/RESEARCH.md#local-verification-record) for the tested setup and [pilot tests](benchmark/REPLAY.md#check-the-statements-independently) for the separate offline suite.

For AnTT files, use the repository's documented checker setup and record the exact command. The clean-checkout CI setup is tracked in [PR #5](https://github.com/Zdgsd/OpenRattle/pull/5); until it is merged, do not assume the setup works from a fresh clone.

In your pull request, report:

- the exact command(s) run;
- whether each command passed, failed or was not run;
- the toolchain and Rattle revision where relevant;
- admitted declarations, rejected declarations, holes and exit status;
- any allowed axioms, unproved modules or external assumptions;
- what the result does not establish.

Do not write "verified" when you mean "the AnTT file parsed" or "the tests passed". Use the evidence labels in STRATEGY.md.

## Pull-request rules

A good pull request should:

1. Solve one coherent problem and remain reviewable.
2. Link the issue or explain why no issue was needed.
3. Describe the behavior or invariant before describing the implementation.
4. Include tests or a clear reason why tests are not applicable.
5. Include proof evidence where the change affects contracts or specifications.
6. State untested paths, remaining holes, axioms and trusted boundaries.
7. Include documentation updates for user-visible changes.
8. Avoid unrelated formatting or generated-file churn.

Do not claim performance or error-rate improvements without a reproducible benchmark and baseline.

The pull-request template is the checklist for every submission. By submitting, you confirm that you have the right to contribute the change under the repository's Apache-2.0 license.

## AI-assisted contributions

AI tools may be used. The person opening the pull request remains responsible for understanding the change, running the available checks, reviewing generated code and disclosing substantial AI-generated implementation where relevant. Do not submit code that you cannot explain or validate. Never include secrets or private data in prompts, commits or logs.

## Review and merge

Maintainers may request a smaller scope, tests, a design issue or clarification of the proof claim. A pull request is not complete until required checks pass and a maintainer has reviewed the scope and evidence. The repository does not promise a particular review time.

Be direct and respectful in review. Critique the change, not the contributor. See CODE_OF_CONDUCT.md.
