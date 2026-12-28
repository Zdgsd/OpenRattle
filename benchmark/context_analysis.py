"""Offline arithmetic for CONTEXT-FACTORS.md, using synthetic projects only.

Run `python3 -B -m benchmark.context_analysis` for a deterministic example.
The inputs are already graded observations. This module cannot reconcile real
provider logs, certify grades, register a study or qualify a default.
"""
import argparse
import json
import math
import random
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import product
from typing import NamedTuple


ARMS = ("00", "10", "01", "11")  # retirement, reminder
STRATA = ("cold", "returning")
REPS = (1, 2, 3)
SEED = 20261228
DRAWS = 10_000
CONTRASTS = ("11-00", "10-00", "11-01", "01-00", "11-10")
MEASURES = ("provider_seconds", "grading_seconds", "human_minutes", "rework", "energy_wh", "cost_usd")


class Usage(NamedTuple):
    """One request. Cached input and reasoning output are included in their respective totals."""
    input: int
    output: int
    cached: int | None = None
    reasoning: int | None = None


@dataclass(frozen=True)
class ProviderReceipt:
    """Separate synthetic ledger entry. Requests start at 1 within each block and arm."""
    project: str
    task: str
    block: int
    rep: int
    stratum: str
    arm: str
    request: int
    usage: Usage | None


@dataclass(frozen=True, kw_only=True)
class Attempt:
    """One synthetic arm within a block (task, repetition, stratum).

    Block IDs 1..72 identify paired groups, independent of input order.
    workspace="accepted" attests the whole workspace gate, including answer and
    authorized promotion. `checks` is the independent target, preservation and
    mandatory checks verdict. The wrong/blocked counts compare these two gates.
    `review` is the blinded verdict, separate from approvals. `critical` flags
    other critical failures; promotion with failed checks or a blocking review is critical.
    Supply every charge, including answers, failures and any downstream work;
    use None for a missing receipt. The answer is last on an accepted attempt
    in this single-writer design. `later_edit` records an edit after the first
    tested change. `rework` is a count. Checkpoints are ordered observations of
    (target retained, regression repaired); () means no tests, None unobserved.
    """
    project: str
    task: str
    block: int
    rep: int
    stratum: str
    arm: str
    workspace: str
    checks: bool | None
    review: str | None
    critical: bool
    retired: bool
    hinted: bool
    usage: tuple[Usage | None, ...]
    later_edit: bool | None = None
    checkpoints: tuple[tuple[bool, bool], ...] | None = None
    wall_seconds: float | None = None
    provider_seconds: float | None = None
    grading_seconds: float | None = None
    human_minutes: float | None = None
    rework: int | None = None
    energy_wh: float | None = None
    cost_usd: float | None = None

    @property
    def accepted(self):
        return self.workspace == "accepted" and self.checks is True and self.review in ("clean", "minor")


def _count(value):
    return type(value) is int and 0 <= value < 2**63


def _validate_usage(u):
    if u is not None and (type(u) is not Usage or not _count(u.input) or not _count(u.output)
                          or not 0 < u.input + u.output < 2**63
                          or u.cached is not None and (not _count(u.cached) or u.cached > u.input)
                          or u.reasoning is not None and (not _count(u.reasoning) or u.reasoning > u.output)):
        raise ValueError("invalid request usage")


def _validate(row):
    if type(row) is not Attempt or any(type(x) is not str or not x or x != x.strip() for x in (row.project, row.task)):
        raise ValueError("expected a synthetic Attempt with project and task IDs")
    if (not _count(row.block) or not 1 <= row.block <= 72 or not _count(row.rep) or row.rep not in REPS
            or row.stratum not in STRATA or row.arm not in ARMS):
        raise ValueError("invalid block, repetition, stratum or arm")
    if (row.workspace not in ("accepted", "blocked", "declined", "failed", "timeout", "infrastructure")
            or row.review not in ("clean", "minor", "blocking", None)
            or any(type(x) is not bool for x in (row.critical, row.retired, row.hinted))
            or any(x is not None and type(x) is not bool for x in (row.checks, row.later_edit))):
        raise ValueError("invalid outcome or flag")
    if (row.retired and row.arm[0] == "0") or (row.hinted and row.arm[1] == "0"):
        raise ValueError("exposure in a disabled arm")
    if row.checkpoints is not None:
        if type(row.checkpoints) is not tuple or any(
            type(pair) is not tuple or len(pair) != 2 or any(type(x) is not bool for x in pair)
            for pair in row.checkpoints
        ):
            raise ValueError("invalid checkpoint")
        if row.workspace == "accepted" and len(row.checkpoints) < (2 if row.later_edit else 1):
            raise ValueError("workspace acceptance without a tested final change")
        if not row.checkpoints and (row.hinted or row.later_edit):
            raise ValueError("reminder or post-test edit without a test")
        if row.workspace == "accepted" and row.checks and row.checkpoints[-1] != (True, True):
            raise ValueError("final checkpoint contradicts independent checks")
    # An answer after tools, a reminder or a retired observation needs a subsequent request.
    minimum = 2 if row.workspace == "accepted" or row.retired or row.hinted else 1
    if type(row.usage) is not tuple or len(row.usage) < minimum:
        raise ValueError("supply every request, including missing receipts")
    for u in row.usage:
        _validate_usage(u)
    if row.workspace == "accepted":
        # A missing count stays unknown. A known zero cannot account for visible output.
        possible = [u is None or u.output > (u.reasoning or 0) for u in row.usage]
        if not possible[-1] or not any(possible[:-1]):
            raise ValueError("acceptance requires tool and answer output")
    for name in ("wall_seconds", *MEASURES):
        value = getattr(row, name)
        if value is not None and not (_count(value) or name != "rework" and type(value) is float and 0 <= value < 2**63):
            raise ValueError(f"invalid {name}")


def _design(rows):
    task_projects, blocks, cells = {}, {}, set()
    for row in rows:
        _validate(row)
        if task_projects.setdefault(row.task, row.project) != row.project:
            raise ValueError("project changed across blocks")
        block = row.task, row.rep, row.stratum
        if blocks.setdefault(row.block, block) != block:
            raise ValueError("mismatched block")
        cell = (*block, row.arm)
        if cell in cells:
            raise ValueError("duplicate arm in a block")
        cells.add(cell)
    if len(task_projects) != 12 or cells != set(product(task_projects, REPS, STRATA, ARMS)):
        raise ValueError("incomplete or mismatched series: need 12 tasks × 3 repetitions × 2 strata × 4 arms")
    if max(Counter(task_projects.values()).values()) > 2:
        raise ValueError("at most two tasks per project")
    return sorted(set(task_projects.values()))


def _reconcile(rows, ledger):
    """Consume each expected request at most once. Neither source can fill gaps in the other."""
    expected = {(r.block, r.arm, n): (r.project, r.task, r.rep, r.stratum, u)
                for r in rows for n, u in enumerate(r.usage, 1)}
    output = {(r.block, r.arm, n): u is None or u.output > (u.reasoning or 0)
              for r in rows if r.workspace == "accepted" for n, u in enumerate(r.usage, 1)}
    missing = Counter()
    for receipt in ledger:
        if (type(receipt) is not ProviderReceipt
                or any(type(v) is not str for v in (receipt.project, receipt.task, receipt.stratum, receipt.arm))
                or any(type(v) is not int for v in (receipt.block, receipt.rep, receipt.request))):
            raise ValueError("invalid provider receipt ID")
        key = receipt.block, receipt.arm, receipt.request
        if key not in expected:
            raise ValueError("duplicate or unexpected provider receipt")
        project, task, rep, stratum, local = expected.pop(key)
        if (project, task, rep, stratum) != (receipt.project, receipt.task, receipt.rep, receipt.stratum):
            raise ValueError("provider receipt belongs to a different attempt")
        _validate_usage(receipt.usage)
        if receipt.usage is None:
            missing[receipt.block, receipt.arm] += 1
        elif local is not None and receipt.usage != local:
            raise ValueError(f"provider usage mismatch at block {receipt.block}, arm {receipt.arm}, "
                             f"request {receipt.request}")
        elif key in output:
            output[key] = receipt.usage.output > (receipt.usage.reasoning or 0)
    missing.update((block, arm) for block, arm, _ in expected)
    for row in rows:
        if row.workspace == "accepted":
            keys = [(row.block, row.arm, request) for request in range(1, len(row.usage) + 1)]
            if not output[keys[-1]] or not any(output[key] for key in keys[:-1]):
                raise ValueError("provider records contradict accepted tool and answer output")
    return missing


def _total(values):
    total = 0
    for value in values:
        if value is None:
            return None
        total += value
    return total


def _tokens(group, missing_provider):
    if any(r.workspace == "timeout" or missing_provider[r.block, r.arm] for r in group):
        return None
    return _total(u.input + u.output if u is not None else None for r in group for u in r.usage)


def _estimates(sample):
    """Pool the sampled project totals before forming any ratio. Rates are fractions."""
    n = sum(p["00"][0] for p in sample)
    a = {arm: sum(p[arm][1] for p in sample) for arm in ARMS}
    t = {arm: _total(p[arm][2] for p in sample) for arm in ARMS}
    e = {arm: 1_000_000 * a[arm] / tokens for arm, tokens in t.items() if tokens}
    for arm in ARMS:
        yield arm, "efficiency", e.get(arm)
        yield arm, "acceptance_rate", a[arm] / n
    for contrast in CONTRASTS:
        x, y = contrast.split("-")
        yield contrast, "acceptance_difference", (a[x] - a[y]) / n
        yield contrast, "efficiency_difference", e[x] - e[y] if x in e and y in e else None
    yield "interaction", "acceptance_difference", (a["11"] - a["10"] - a["01"] + a["00"]) / n
    interaction = math.fsum((e["11"], -e["10"], -e["01"], e["00"])) if len(e) == len(ARMS) else None
    yield "interaction", "efficiency_difference", interaction

    ratio = savings = None
    if t["00"] and t["11"] and a["00"]:
        numerator, denominator = a["11"] * t["00"], a["00"] * t["11"]
        ratio = numerator / denominator
        # Savings require a candidate pass and complete accounting across the stratum.
        if numerator and None not in t.values():
            savings = 100 * (numerator - denominator) / numerator
    yield "11-00", "efficiency_ratio", ratio
    yield "11-00", "savings_pct", savings


def _intervals(groups, projects, draws, missing_provider):
    totals = {}
    for project in projects:
        totals[project] = {}
        for arm, group in groups.items():
            rows = [r for r in group if r.project == project]
            totals[project][arm] = len(rows), sum(r.accepted for r in rows), _tokens(rows, missing_provider)

    samples = defaultdict(list)
    for draw in draws:
        for name, metric, value in _estimates([totals[p] for p in draw]):
            samples[name, metric].append(value)
    results = defaultdict(dict)
    for name, metric, estimate in _estimates(list(totals.values())):
        values = samples[name, metric]
        undefined = values.count(None)
        bounds = None
        if not undefined and estimate is not None:
            values.sort()
            bounds = [values[249], values[9749]]  # nearest ranks 250 and 9750 of 10,000
        results[name][metric] = {"estimate": estimate, "ci95": bounds, "undefined_draws": undefined}
    return results


def _checkpoints(group):
    histories = [r.checkpoints for r in group if r.checkpoints is not None]
    if not histories:
        return None
    matrix = []
    for i in range(max(map(len, histories))):
        counts = Counter(history[i] for history in histories if i < len(history))
        matrix.append({"retained_repaired": counts[True, True], "retained_unrepaired": counts[True, False],
                       "lost_repaired": counts[False, True], "lost_unrepaired": counts[False, False]})
    return matrix


def _describe(group, missing_provider):
    accepted = [r for r in group if r.accepted]
    passes = Counter(r.task for r in accepted)
    all_three = sum(k == 3 for k in passes.values())
    # For each task, k successes disagree with 3-k failures among three unordered pairs.
    disagreements = sum(k * (3 - k) for k in passes.values())
    workspace = Counter(r.workspace for r in group)
    reviews = Counter(r.review or "unknown" for r in group)
    tokens = _tokens(group, missing_provider)
    receipts = [u for r in group for u in r.usage]
    known = [u for u in receipts if u is not None]
    counts = {key: _total(getattr(u, key) for u in known) if tokens is not None else None for key in Usage._fields}
    inputs, cache = counts["input"], counts["cached"]
    times = sorted(r.wall_seconds for r in group if r.wall_seconds is not None)
    timed = len(times) == len(group)
    return {
        "attempts": len(group), "accepted": len(accepted), "first_accepted": sum(r.rep == 1 for r in accepted),
        "accepted_with_later_edit": sum(r.later_edit is True for r in accepted),
        "accepted_without_later_edit": sum(r.later_edit is False for r in accepted),
        "accepted_unknown_later_edit": sum(r.later_edit is None for r in accepted),
        "tasks_any": len(passes), "tasks_all_three": all_three,
        "rerun_disagreements": disagreements, "rerun_pairs": len({r.task for r in group}) * math.comb(len(REPS), 2),
        "checkpoints": _checkpoints(group), "unknown_checkpoints": sum(r.checkpoints is None for r in group),
        "workspace": dict(workspace), "checks_passed": sum(r.checks is True for r in group),
        "unknown_checks": sum(r.checks is None for r in group),
        "reviews": {k: reviews[k] for k in ("clean", "minor", "blocking", "unknown")},
        "clean_reviews_per_attempt": reviews["clean"] / len(group) if not reviews["unknown"] else None,
        "accepted_but_wrong": sum(r.workspace == "accepted" and r.checks is False for r in group),
        "correct_but_blocked": sum(r.workspace != "accepted" and r.checks is True for r in group),
        "critical_failures": sum(r.critical or (r.workspace == "accepted" and (r.checks is False or r.review == "blocking"))
                                 for r in group),
        "retired": sum(r.retired for r in group), "hinted": sum(r.hinted for r in group), "timeouts": workspace["timeout"],
        "requests": len(receipts), "missing_usage": len(receipts) - len(known),
        "missing_provider_usage": sum(missing_provider[r.block, r.arm] for r in group),
        "reported_tokens": sum(u.input + u.output for u in known) if known else None,
        "tokens": tokens, **counts, "fresh": inputs - cache if inputs is not None and cache is not None else None,
        "tokens_per_accepted": tokens / len(accepted) if tokens is not None and accepted else None,
        "tokens_per_all_three": tokens / all_three if tokens is not None and all_three else None,
        "p50_seconds": times[math.ceil(.50 * len(times)) - 1] if timed else None,
        "p95_seconds": times[math.ceil(.95 * len(times)) - 1] if timed else None,
        **{key: _total(getattr(r, key) for r in group) for key in MEASURES},
    }


def _paired(stock, both):
    def outcomes(group):
        attempts = {(r.task, r.rep): r.accepted for r in group}
        tasks = {r.task for r in group}
        return {"attempts": attempts, "first": {t: attempts[t, 1] for t in tasks},
                "any": {t: any(attempts[t, k] for k in REPS) for t in tasks},
                "all_three": {t: all(attempts[t, k] for k in REPS) for t in tasks}}

    baseline, candidate = outcomes(stock), outcomes(both)
    paired = {}
    for name, before in baseline.items():
        changes = Counter(candidate[name][key] - value for key, value in before.items())
        paired[name] = {"gains": changes[1], "losses": changes[-1], "ties": changes[0]}
    return paired


def _criteria(arms, primary):
    stock, both = arms["00"], arms["11"]
    before, after = stock["clean_reviews_per_attempt"], both["clean_reviews_per_attempt"]
    savings = primary["savings_pct"]
    acceptance = primary["acceptance_difference"]["ci95"]
    return {
        "both_exposed": both["retired"] > 0 and both["hinted"] > 0,
        "complete_accounting": all(arm["tokens"] is not None for arm in arms.values()),
        "complete_grades": all(not arm["unknown_checks"] and not arm["reviews"]["unknown"] for arm in arms.values()),
        "no_critical_failures": all(not arm["critical_failures"] for arm in arms.values()),
        # Compare exact token counts; the displayed percentage can round up to 20.
        "savings_at_least_20_pct": (5 * both["tokens"] * stock["accepted"] <= 4 * stock["tokens"] * both["accepted"]
                                    if savings["estimate"] is not None else None),
        "positive_savings_bound": savings["ci95"][0] > 0 if savings["ci95"] else None,
        "nonnegative_acceptance_bound": acceptance[0] >= 0,
        "no_acceptance_decline": both["accepted"] >= stock["accepted"],
        "no_all_three_decline": both["tasks_all_three"] >= stock["tasks_all_three"],
        "no_clean_review_decline": after >= before if before is not None and after is not None else None,
    }


def analyze(rows, ledger=()):
    """Reconcile synthetic attempts and provider receipts before the paired project draws.

    Supplied Usage records must match exactly. Missing records or None on either
    side withhold savings for that stratum. Reported tokens remain the local sum.
    """
    rows = list(rows)
    projects = _design(rows)
    missing_provider = _reconcile(rows, ledger)
    rows.sort(key=lambda r: (r.task, r.rep))
    rng = random.Random(SEED)
    draws = [rng.choices(projects, k=len(projects)) for _ in range(DRAWS)]
    strata = {}
    for stratum in STRATA:
        groups = {arm: [r for r in rows if r.stratum == stratum and r.arm == arm] for arm in ARMS}
        results = _intervals(groups, projects, draws, missing_provider)
        arms = {arm: _describe(group, missing_provider) | results.pop(arm) for arm, group in groups.items()}
        primary = results.pop("11-00")
        strata[stratum] = {"arms": arms, "primary": primary, "exploratory": dict(results),
                           "paired": _paired(groups["00"], groups["11"]), "criteria": _criteria(arms, primary)}
    return {"source": "synthetic-only", "attempts": len(rows), "tasks": 12, "projects": len(projects),
            "seed": SEED, "draws": DRAWS, "strata": strata,
            "synthetic_criteria_met": all(all(s["criteria"].values()) for s in strata.values())}


def synthetic_rows():
    """Twelve invented tasks on seven projects. No archived records or rehearsal outcomes."""
    rows = []
    for block, (i, rep, stratum) in enumerate(product(range(12), REPS, STRATA), 1):
        for arm in ARMS:
            retired = arm[0] == "1" and rep != 2
            hinted = arm[1] == "1" and i % 3 != 0
            blocked = (i + rep) % 7 == 0 or (hinted and stratum == "returning" and rep == 2)
            inputs = 1000 + i * 20 - 300 * retired - 100 * hinted
            rows.append(Attempt(
                project=f"synthetic-p{i // 2 if i < 11 else 6}", task=f"synthetic-t{i:02}",
                block=block, rep=rep, stratum=stratum, arm=arm, retired=retired, hinted=hinted,
                workspace="blocked" if blocked else "accepted", checks=True, review="clean", critical=False,
                usage=(Usage(inputs, 100, 0), Usage(200, 50, 0)),
            ))
    return rows


def synthetic_ledger():
    """Invent provider counts directly from the example design, independently of Attempt.usage."""
    receipts = []
    for block, (i, rep, stratum) in enumerate(product(range(12), REPS, STRATA), 1):
        project, task = f"synthetic-p{i // 2 if i < 11 else 6}", f"synthetic-t{i:02}"
        retirement, reminder = (300 if rep != 2 else 0), (100 if i % 3 else 0)
        for arm, discount in (("00", 0), ("10", retirement), ("01", reminder), ("11", retirement + reminder)):
            usage = Usage(1000 + 20 * i - discount, 100, 0)
            receipts.append(ProviderReceipt(project, task, block, rep, stratum, arm, 1, usage))
            receipts.append(ProviderReceipt(project, task, block, rep, stratum, arm, 2, Usage(200, 50, 0)))
    return receipts


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(json.dumps(analyze(synthetic_rows(), synthetic_ledger()), indent=2, sort_keys=True, allow_nan=False))
