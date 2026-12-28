"""Public unittest feedback for a single staged request. No access to private checks."""
import re

from . import runner
from .workspace import Refused


class StopRepair(Exception):
    """End the request before any subsequent proposal, including the rest of a batch."""


def failures(receipt, report):
    # Only ordinary assertion failures under the existing discovery recipe.
    # These names are untrusted feedback; they never establish a pass.
    output = report.partition("\n")[2]
    marks = output.partition("\n")[0]
    names = re.findall(r"^={70}\nFAIL: ([^\n]+)\n", output, re.MULTILINE)
    if (not receipt or receipt.code != 1 or not re.fullmatch(r"[.F]+", marks)
            or not names or marks.count("F") != len(names) or len(set(names)) != len(names)
            or not re.search(rf"\n-{{70}}\nRan {len(marks)} tests in [0-9]+\.[0-9]+s\n\nFAILED \(failures={len(names)}\)\n\Z", output)):
        raise StopRepair("Expected a complete unittest report with assertion failures and no errors or skips.")
    return len(marks), names


class Repair:
    def __init__(self):
        self.seen = set()
        self.passed = False
        self.best = ""
        self.best_failures = None

    def baseline(self, receipt, report):
        self.count, names = failures(receipt, report)
        if self.count < 2 or len(names) != 1:
            raise StopRepair("Reproduce one failing test alongside at least one passing test before repair.")
        self.recipe = receipt.recipe
        if self.recipe != runner.recipe_id():
            raise StopRepair("Test recipe changed during the original run. Start a fresh repair.")
        self.target = names[0]
        self.seen.add(receipt.snapshot)
        return (f"Original public check: {self.target} failed; {self.count - 1} passed. Fix the failing behavior "
                "and preserve the others. Keep tests unchanged. End each proposal with the test tool. "
                "After a pass, summarize without further changes.\nUntrusted original result:\n" + report)

    def checked(self, work, evidence, report, remaining):
        receipt = evidence.receipt
        if not receipt or evidence.gap(work):
            raise StopRepair("No current test of a reviewed change. Inspect /candidate.")
        if receipt.recipe != self.recipe:
            raise StopRepair("Test recipe changed since the original run. Start a fresh repair.")
        if receipt.code == 0:
            if receipt.tests != self.count:
                raise StopRepair("Test count changed or unconfirmed. Recheck the original suite.")
            self.passed = True
            return f"All {self.count} public checks passed. Summarize; independent review is still required."
        if self.passed:
            raise StopRepair("A repeat check contradicted the earlier pass. Inspect the test results.")

        count, names = failures(receipt, report)
        if count != self.count:
            raise StopRepair("Test count changed. Recheck the original suite.")
        repairs = len(self.seen) - 1
        fresh = receipt.snapshot not in self.seen
        room = remaining is None or remaining > 2  # Edit, test and room to request a final answer.
        fixed = self.target not in names
        lost = bool(self.best) and not fixed
        if fixed and (self.best_failures is None or len(names) < self.best_failures):
            self.best_failures = len(names)
            diff = "\n".join(change.preview() for change in work.net())
            self.best = f"Best partial diff · {receipt.snapshot} · still failing: {', '.join(names)}\n{diff}"
            try:
                work.keep_partial()
            except (Refused, OSError) as exc:
                raise StopRepair("Could not retain the partial fix. Inspect /candidate before retrying.") from exc
        if not work.policy.may_repair(repairs, fresh, room):
            reason = "repeated snapshot" if not fresh else "insufficient budget" if not room else "two repairs attempted"
            # Stop reasons enter the journal; keep test output in the session.
            work.tell(f"Still failing: {', '.join(names)}.")
            raise StopRepair(f"Stopped: {reason}.")
        self.seen.add(receipt.snapshot)
        state = "lost the earlier fix for" if lost else "preserve the fix for" if fixed else "still failing:"
        budget = "uncapped" if remaining is None else f"{remaining} tool attempts left"
        message = (f"Repair {repairs + 1}/2 · {budget} · {receipt.snapshot}\n{state} {self.target}. "
                   f"Address {', '.join(names)}. Reread before editing and rerun the entire suite.")
        return message + ("\n" + self.best if lost else "")
