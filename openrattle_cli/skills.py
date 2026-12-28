"""Reviewed, text-only adaptations. Upstream revisions and MIT terms: notices/skills.txt."""

PONYTAIL = ("Check callers. Reuse existing code for the smallest complete, readable fix. "
            "Preserve validation, error handling, security and accessibility. "
            "Add regression tests for changed logic. Verify and report gaps briefly.")

# The slash prevents collisions with saved project skill IDs. No paths are resolved.
BUILTINS = {
    "ecc/coding-standards": "Review naming, duplication, mutation and error paths. Follow local conventions. "
                            "Show the smallest readable change and identify its callers.",
    "ecc/tdd-workflow": "Capture the failing behavior and a nearby valid case. Confirm the failure reason, "
                        "make a minimal fix and rerun both checks before refactoring.",
    "ecc/ai-regression-testing": "Trace the original failure through every caller. Add a regression that fails "
                                 "before the fix. Check parity between fixture and production paths.",
    "ecc/verification-loop": "Check the diff, build, types, lint, tests, coverage and sensitive data exposure. "
                             "Report commands, failures, skipped checks and remaining risks separately.",
    "ecc/python-patterns": "Use existing Python idioms, precise types at boundaries, context managers for "
                           "resources and specific exceptions. Preserve error context.",
    "ecc/python-testing": "Use the project's test framework, isolated fixtures and table-driven boundary cases. "
                          "Mock external effects only. Assert behavior and cleanup on failure.",
    "ecc/rust-patterns": "Prefer borrowing to cloning. Express distinct states with enums and recoverable "
                         "errors with Result. Check ownership and thread safety at boundaries.",
    "ecc/api-design": "Check resources, method semantics, status codes, error shape, pagination and "
                      "backwards compatibility. Include invalid input and access checks.",
    "ecc/frontend-patterns": "Keep state near its owner. Cover loading, errors, empty data and keyboard use. "
                             "Check effect cleanup and measure before memoizing.",
    "ecc/backend-patterns": "Trace validation, authorization and failure handling through the data layer. "
                            "Check transaction scope, query counts and cache invalidation.",
    "ecc/security-review": "Review trust boundaries, permissions, input validation, secret handling and "
                           "dependencies. Report evidence and defensive fixes without disclosing secrets.",
}
