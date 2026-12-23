# Contributing to OpenRattle

OpenRattle is early research software. Contributions are welcome in Rattle implementation, AnTT models, tests, negative controls, threat analysis, reproducibility, and documentation.

## Before opening an issue

1. Read README.md for the current implementation and limitations.
2. Read ROADMAP.md to see what is planned and what counts as complete.
3. Read STRATEGY.md for module boundaries and proof terminology.
4. Search existing issues and pull requests.

For a substantial change, open an issue first. For a typo or small isolated fix, a pull request is fine.

## Good ways to contribute

- Add transition tests for duplicate IDs, mismatched results, late results, and budget exhaustion.
- Review whether each AnTT declaration corresponds to an actual Rattle property.
- Add negative controls showing that a weakened invariant is detected.
- Improve clean-checkout builds and AnTT checks.
- Review the threat model for shell, filesystem, provider, and process boundaries.
- Improve setup instructions and technical documentation.

## Development setup

Requirements: Linux, Git, Bash, Rust via rustup, and Bazel for the REPL.

Fetch the pinned Rattle and rattle-json source:

```sh
bash tools/setup-rattle-source.sh
```

Build the AnTT checker and run the same gate used in CI:

```sh
(
  cd "$HOME/.cache/rattle-agent-src/rattle/antt"
  cargo build --release -p antt
)

ANTTPATH="$HOME/.cache/rattle-agent-src/rattle/antt/target/release/antt" \
  bash tools/check-specs.sh
```

Build the terminal prototype:

```sh
bazel build //:repl
```

The setup script pins source revisions and restores the sibling layout required by the current Bazel module configuration. The CI workflow runs the checker gate from a clean checkout and uploads the machine-readable evidence record.

## Tests and proof evidence

Run the narrowest relevant test first, then the broader checks available in your environment. Record exact commands and actual output.

In your pull request, report:

- the exact command(s) run;
- whether each command passed, failed, or was not run;
- the toolchain and Rattle revision where relevant;
- admitted declarations, rejected declarations, holes, axioms, and exit status;
- unproved modules, external assumptions, and security impact;
- what the result does not establish.

Do not write "verified" when you mean "the AnTT file parsed" or "the tests passed". Use the evidence categories in STRATEGY.md.

## Pull-request rules

A good pull request should:

1. Solve one coherent problem and remain reviewable.
2. Link the issue or explain why no issue was needed.
3. Describe the behavior or invariant before the implementation.
4. Include tests or explain why they are not applicable.
5. Include proof evidence where the change affects contracts or specifications.
6. State untested paths, remaining holes, axioms, and trusted boundaries.
7. Include documentation updates for user-visible changes.
8. Avoid unrelated formatting or generated-file churn.

Do not claim performance or error-rate improvements without a reproducible benchmark and baseline.

The pull-request template is the checklist for every submission. By submitting, you confirm that you have the right to contribute the change under the repository's Apache-2.0 license.

## AI-assisted contributions

AI tools may be used. The person opening the pull request remains responsible for understanding the change, running the available checks, reviewing generated code, and disclosing substantial AI-generated implementation where relevant. Do not submit code that you cannot explain or validate. Never include secrets or private data in prompts, commits, or logs.

## Review and merge

Maintainers may request a smaller scope, tests, a design issue, or clarification of the proof claim. A pull request is not complete until required checks pass and a maintainer has reviewed the scope and evidence. The repository does not promise a particular review time.

Be direct and respectful in review. Critique the change, not the contributor. See CODE_OF_CONDUCT.md.
