"""Bounded, content-free provider observations for one workspace turn."""
from benchmark.replay import natural, require

from .state import MAX_BATCH


PHASES = ("initial", "after_edit", "after_test", "repair")
PAUSES = ("read_stall", "no_progress", "verification_budget", "repair", "unknown_edit")
DETAILS = {"input_tokens": "input", "cached_tokens": "cached", "cache_creation_tokens": "cache writes",
           "output_tokens": "output", "reasoning_tokens": "reasoning"}


def record(phases, phase, outcome, elapsed, counts):
    """Build a complete replacement before publishing it: Ctrl-C can interrupt any update."""
    updated = phases.copy()
    for i, old in enumerate(phases):
        if old["phase"] == phase and old["outcome"] == outcome:
            row = old.copy()
            updated[i] = row
            break
    else:
        row = {"phase": phase, "outcome": outcome, "requests": 0, "provider_us": 0, "missing": 0, "counts": {}}
        updated.append(row)
    row["requests"] += 1
    row["provider_us"] += round(elapsed * 1_000_000)
    if counts is None:
        row["missing"] += 1
    elif row["counts"]:
        # Never extrapolate a detail from just some of the counted replies.
        prior = row["counts"]
        row["counts"] = {k: prior[k] + n for k, n in counts.items() if k in prior}
    else:
        row["counts"] = counts
    return updated


def totals(phases, outcome):
    if not phases or outcome == "interrupted" or any(r["missing"] for r in phases):
        return None, None
    total = sum(r["counts"]["total_tokens"] for r in phases)
    if any("output_tokens" not in r["counts"] for r in phases):
        return total, None
    return total, sum(r["counts"]["output_tokens"] for r in phases)


def describe(phases):
    for row in phases:
        counts, missing = row["counts"], row["missing"]
        amount = f"{counts['total_tokens']:,} {'observed' if missing else 'tokens'}" if counts else "tokens unknown"
        parts = [row["phase"].replace("_", " "), f"{row['outcome']} ×{row['requests']}", amount]
        if missing:
            parts.append(f"{missing} missing")
        parts.extend(f"{counts[key]:,} {label}" for key, label in DETAILS.items() if key in counts)
        yield " · ".join(parts)


def check_batches(request, phases):
    calls, omitted = request["calls"], request["omitted"]
    staged = request["scope"] == "stage-python"
    # A repair starts with at most three local attempts: baseline, restore, retest.
    local = sum(op["provider"] is None for op in calls)
    attempts = len(calls) - local + omitted
    minimum = attempts - min(omitted, 3 - local if staged else 0)
    batches = sum(r["requests"] for r in phases if r["outcome"] == "tools")
    interrupted = request["end"]["outcome"] == "interrupted"
    require(minimum <= MAX_BATCH * batches and batches <= attempts + interrupted, "inconsistent tool batch count")
    if omitted:
        return

    # With complete history, each group needs a possible start in the recorded operations.
    possible = {"initial"}
    starts = {name: 0 for name in PHASES}
    for op in calls:
        if op["provider"] is not None:
            for phase in possible:
                starts[phase] += 1
        result = op.get("result", {})
        if result.get("outcome") == "applied" and "repair" not in possible:
            possible = {"after_edit"}
        if "initial" not in possible and op["tool"] == "test" and not op["events"][0].startswith("refused-"):
            possible = {"after_edit"}
            if staged and local and result.get("code") == 1:
                possible = {"repair"}
            elif "code" in result:
                # A result is saved before sandbox cleanup can prevent delivery of the receipt.
                possible.add("after_test")
    if interrupted:  # The final batch may have stopped before the first tool was charged.
        for phase in possible:
            starts[phase] += 1
    if request["end"].get("observed") is not None:
        possible.discard("after_edit")
    for row in phases:
        require(row["requests"] <= starts[row["phase"]] if row["outcome"] == "tools" else row["phase"] in possible,
                "inconsistent inference phase")


def check_inference(request):
    """Check internal consistency on reopen. No provider or current project is consulted."""
    end = request["end"]
    data, outcome = end["inference"], end["outcome"]
    require(isinstance(data, dict) and data.keys() == {"stop", "requests", "phases"}
            and natural(data["requests"]) and isinstance(data["phases"], list)
            and len(data["phases"]) <= len(PHASES) + 1, "invalid inference summary")
    phases, stop = data["phases"], data["stop"]
    seen = set()
    for row in phases:
        require(isinstance(row, dict) and row.keys() == {"phase", "outcome", "requests", "provider_us", "missing", "counts"}
                and row["phase"] in PHASES and row["outcome"] in ("tools", "answer", "model_error", "interrupted", "timeout")
                and natural(row["provider_us"]) and natural(row["requests"]) and natural(row["missing"])
                and 0 < row["requests"] and row["missing"] <= row["requests"], "invalid inference phase")
        if row["outcome"] == "tools":
            require(row["phase"] not in seen, "duplicate inference phase")
            seen.add(row["phase"])
        else:
            require(row is phases[-1] and row["requests"] == 1, "invalid final inference")
        counts = row["counts"]
        known = row["requests"] - row["missing"]
        require(isinstance(counts, dict) and counts.keys() <= DETAILS.keys() | {"total_tokens"}
                and all(natural(n) for n in counts.values()), "invalid token counts")
        if not known:
            require(not counts, "unexpected token counts")
            continue
        total = counts.get("total_tokens", 0)
        inputs, outputs = counts.get("input_tokens"), counts.get("output_tokens")
        require(known <= total <= known * (2**63 - 1) and all(n <= total for n in counts.values())
                and (inputs is None or outputs is None or inputs + outputs == total)
                and (not {"cached_tokens", "cache_creation_tokens"}.intersection(counts) or (inputs is not None
                     and counts.get("cached_tokens", 0) + counts.get("cache_creation_tokens", 0) <= inputs))
                and ("reasoning_tokens" not in counts or (outputs is not None and counts["reasoning_tokens"] <= outputs)),
                "inconsistent token counts")
    last = phases[-1]["outcome"] if phases else None
    check_batches(request, phases)
    if outcome == "interrupted":
        # Cancellation can also arrive while reporting the last provider outcome.
        require(stop in ("interrupted", "timeout"), "invalid interruption")
    elif stop == "timeout":
        require(outcome == "model_error" and last == "timeout" and phases[-1]["missing"], "invalid timeout")
    elif outcome == "paused":
        require(stop in PAUSES and last in (None, "tools"), "invalid inference pause")
    else:
        expected = {"answered": ("answer",), "model_error": ("model_error",), "unavailable": (None,),
                    "budget": (None, "tools"), "declined": (None, "tools")}
        require(isinstance(outcome, str) and outcome == stop and last in expected.get(outcome, ()), "invalid inference stop")
    require(data["requests"] == sum(r["requests"] for r in phases)
            and all(n is None or natural(n) for n in (end["tokens"], end["output"]))
            and totals(phases, outcome) == (end["tokens"], end["output"]), "inconsistent inference summary")
