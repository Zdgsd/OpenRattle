"""Inspect the built proof modules: the top-level theorem hash can omit a corollary."""
import json
import os
import re
import subprocess
import unittest

from benchmark.replay_checks import ROOT


BIN = ROOT / "bazel-bin"
CLOSE = "tool_loop-impl-Loop-close_batch"


def entry(lines, prefix):
    matches = [line for line in lines if line.startswith(prefix)]
    if len(matches) != 1:
        raise AssertionError(f"Expected one {prefix}, found {len(matches)}")
    return matches[0]


@unittest.skipUnless(os.environ.get("ANTTPATH"), "set ANTTPATH to inspect the compiled proofs")
class CompletionProjection(unittest.TestCase):
    def module_lines(self, artifact, name):
        module = BIN / f"{artifact}.cache" / f"Rattle-agent-crate-{name}.oantt"
        output = subprocess.check_output([os.environ["ANTTPATH"], "print", module], encoding="utf-8", timeout=30)
        lines = output.splitlines()
        for key in ("holes", "axioms", "rests-on"):
            self.assertEqual([line for line in lines if line.startswith(f"--@ {key} ")], [f"--@ {key} []"])
        return lines

    def check_module(self, artifact):
        lines = self.module_lines(artifact, "proofs")
        interface, = (json.loads(line.removeprefix("--@ interface ")) for line in lines if line.startswith("--@ interface "))
        public = {item["spelling"] for item in interface["exports"] if item["pub"]}
        self.assertLessEqual({"pending_ids", "same_id", "ValidIds", "append_valid", "History", "Batch",
                              "fresh_batch", "proposed", "runs_after", "batch_state", "close_exit", "batch_exit",
                              "batch_drained", "batch_closed", "created", "turned", "attempted", "completed",
                              "registered_name", "Reply", "next_reply", "reply_of", "batch_reply"}, public)

        def theorem(name):
            self.assertIn(name, public)
            return entry(lines, f'sealed "Rattle-agent-crate-proofs.{name}"')

        for method, model in {"is_pending": ("contains",), "dispatch": ("dispatched",),
                              "turn": ("dispatched", "contains"),
                              "complete": ("contains", "completes", "remove_first")}.items():
            statement = theorem(method + "_projects")
            self.assertIn(f"tool_loop-impl-Loop-{method}-ensures", statement)
            for name in model:
                self.assertIn(f'"Rattle-agent-specs.tool-loop.{name}"', statement)
        for method in ("attempt", "turn"):
            self.assertIn(f"tool_loop-impl-Loop-{method}-ensures", theorem("charged_turn"))
        for part in ("tool_loop-impl-Loop-attempt-ensures", "(. id now)", "(. args now)", "(. name now)",
                     "(. (. s old) tools)", "program"):
            self.assertIn(part, theorem("run_fields"))
        for method in ("new", "turn", "attempt", "complete"):
            statement = theorem(method + "_valid")
            self.assertIn(f"tool_loop-impl-Loop-{method}-ensures", statement)
            self.assertIn(".ValidIds", statement)
        self.assertIn('"Rattle-agent-specs.tool-loop.contains"', theorem("complete_valid"))
        self.assertEqual(theorem("repeat_refused").count("tool_loop-impl-Loop-complete-ensures"), 2)
        for part in (".History", ".ValidIds", "(. s tools)", "(. s spent)", "(. s budget)"):
            self.assertIn(part, theorem("history_valid"))

        self.check_batch(lines, self.module_lines(artifact, "invariants"))

        # Check each return site. A clause for the final return cannot stand in for an early refusal.
        implementations = self.module_lines(artifact, "theorems")
        scan = ("returns-then-eq", "returns")
        turn = ("returns-then-len-eq0", "returns-then-is_pending", "returns")
        for method, (sites, clauses) in {
            "new": (("returns",), ("",)),
            "lookup": (scan, ("selected",)),
            "is_pending": (scan, ("present", "absent")),
            "dispatch": (("returns",), ("selection",)),
            "turn": (turn, ("", "cap_preserved", "within_cap", "tools_preserved", "identity", "selection", "pending")),
            "attempt": (("returns",), ("", "unnamed-2", "cut", "charged", "tools_preserved", "reservations")),
            "complete": (scan, ("tools_preserved", "cap_preserved", "spent_preserved", "pending_length",
                                "on_success", "on_refusal", "absent")),
            "close_batch": (("returns",), ("tools_preserved", "cap_preserved", "spent_preserved", "drained")),
        }.items():
            start = f'"Rattle-agent-crate-theorems.tool_loop-impl-Loop-{method}.@unfolding" ='
            body = entry(implementations, start)
            if method == "close_batch":
                self.assertEqual(body.count("(in_bounds-value "), 1)
                for goal in ("loop-self-init", "loop-self-preserved", "returns-clause-drained"):
                    self.assertIn(f'({goal} ((def "Rattle-agent-crate-proofs.{CLOSE}-{goal}"', body)
            for site in sites:
                for clause in clauses:
                    goal = f"{site}-clause-{clause}" if clause else site
                    self.assertEqual(body.count(f"({goal} "), 1, f"{method}: {goal}")

    def check_batch(self, proofs, invariants):
        # Inspect the pinned printer's declarations and proof dependencies separately.
        def require(line, *parts):
            for part in parts:
                self.assertIn(part, line, f"{line.split()[0]}: missing {part}")

        def statement(name, binders, *parts):
            line = entry(proofs, f'sealed "Rattle-agent-crate-proofs.{name}"')
            # Count the target and implicit arguments too. An extra premise can exclude every nonempty batch.
            self.assertEqual(line.count("(Pi "), binders, name)
            require(line, *parts)

        def body(name, *parts, dependencies=None):
            line = entry(proofs, f'"Rattle-agent-crate-proofs.{name}.@unfolding" =')
            require(line, *parts)
            if dependencies is not None:
                # A new helper can reconstruct the chain from endpoints while keeping the statement unchanged.
                local = re.findall(r'\(def "Rattle-agent-crate-(?:proofs|invariants)\.([^" ]+)"', line)
                self.assertEqual(set(local), dependencies, name)

        # Count every proposal, even a cut. Append the requested ID only for Run.
        require(entry(proofs, '  "Rattle-agent-crate-proofs.fresh_batch" :'), 'Loop-new-ensures',
                '.Batch" this_target tools "cap" state (lit nat []) (con "std.List.Defs.List"."std.List.Defs.[]")')
        require(entry(proofs, '  "Rattle-agent-crate-proofs.proposed" :'),
                '.Batch" this_target tools "cap" (. s old) n ids', 'Loop-attempt-ensures', 's) id) name) args) result)',
                '.Batch" this_target tools "cap" (. s new) (con "Prim.Native.Nat.ℕ"."Prim.Native.Nat.suc" n)',
                '.runs_after") this_target) ids) (. id now)) result)')
        require(entry(proofs, '"Rattle-agent-crate-proofs.runs_after" ='), 'ids) (lam v', 'std.Bool.cond',
                '.is_run") this_target) v)', 'std.List.Defs.◌++◌', 'ids) (con "std.List.Defs.List"."std.List.Defs.◌∷◌" id ',
                '"std.List.Defs.[]")))) ids)')
        statement("batch_state", 7, '.Batch" 𝓁) this_target) tools) "cap") s) n) ids)',
                  '(. s spent)) (((def "Prim.Native.Nat.min") n) "cap")', '.pending_ids.@abbrev") (. s pending))) ids)')
        body("batch_state", '.attempted"', '.charged_turn"', '.turn_projects"')

        # The proposal count includes previous cuts. The model predicts all five replies.
        def rule(name, labels, *parts):
            line = entry(proofs, f'"Rattle-agent-crate-proofs.{name}" =')
            require(line, *parts)
            constructors = re.findall(r'\.Reply"\."Rattle-agent-crate-proofs\.([a-z_]+)"', line)
            self.assertEqual(constructors, labels, name)

        # Keep both sides of the equality fixed: merging two labels on both sides can still compile.
        rule("reply_of", ["cut", "run", "unknown", "empty_id", "duplicate"],
             'elim "std.Option.Option"', 'elim "Rattle-agent-types.tool_loop-Verdict"')
        rule("next_reply", ["cut"], '"native.Bool.leb") "cap") n)', '.charged_reply") this_target) tools) ids) id) name)')
        rule("charged_reply", ["empty_id", "duplicate", "run", "unknown"],
             'tool-loop.same") id) (con "std.List.Defs.List"."std.List.Defs.[]")', 'tool-loop.contains") id) ids)',
             'tool-loop.dispatched") ((def "Rattle-agent-crate-proofs.tool_names.@abbrev") tools)) name)')
        statement("batch_reply", 14, '.Batch" 𝓁) this_target) tools) "cap") (. s old)) n) ids)',
                  'Loop-attempt-ensures', 's) id) name) args) result)', '.reply_of") this_target) result)',
                  '.next_reply") this_target) tools) "cap") n) ids) (. id now)) (. name now))')
        body("batch_reply", '(. s old)) ids) prior)', 's) id) name) args) v) post)', 's) id) name) args) v) turn)',
             dependencies={"batch_state", "history_valid", "charged_turn", "turn_reply", "pending_ids.@abbrev",
                           "ValidIds", "next_reply", "charged_reply", "reply_of", "batch_reply.@call-1", "batch_reply.@call-2"})

        # The public postcondition gives endpoints. A constructed chain between them cannot identify the loop steps.
        require(entry(proofs, '  "Rattle-agent-crate-proofs.batch_drained" :'),
                '.History" this_target tools "cap" (. s old)', CLOSE + '-ensures', '.History" this_target tools "cap" (. s new)')
        endpoints = ('.Batch" 𝓁) this_target) tools) "cap") (. s old)) n) ids)',
                     '.History" 𝓁) this_target) tools) "cap") (. s new)',
                     '(. (. s new) pending)) (con "std.List.Defs.List"."std.List.Defs.[]")',
                     '(. (. s new) spent)) (((def "Prim.Native.Nat.min") n) "cap")')
        statement("batch_closed", 11, *endpoints, CLOSE + '-ensures', '.ValidIds") this_target) ids)')
        body("batch_closed", '.batch_drained"', '(. (. post lower) drained)',
             dependencies={"batch_state", "history_valid", "ValidIds", "pending_ids.@abbrev"})

        require(entry(invariants, f'"Rattle-agent-crate-invariants.{CLOSE}" ='),
                '.Closing" 𝓁) this_target) (. (. (. now args) self) old)) (. (. now self) old)) 0)')
        require(entry(invariants, '  "Rattle-agent-crate-invariants.close_head" :'),
                '.Closing" this_target start (. s old) ids', 'native.List.get_elem?', '(. (. s old) pending)) (lit nat [])',
                'std.Option.some" (rec (id (. id now)))', 'Loop-complete-ensures', 's) id) (con "std.Bool.Bool"."std.Bool.true")',
                '.Closing" this_target start (. s new)', 'std.List.Defs.◌++◌', 'std.List.Defs.◌∷◌" (. id now)')
        body(CLOSE + "-loop-self-init", '.begin_close"', dependencies=set())
        body(CLOSE + "-loop-self-preserved", 'loop-self) invariant)', 'assert!borrow-complete) new)', 'assert!deref) result)',
             'assert!complete) ensures) absent)', 'Loop-complete-ensures', '.close_head"', 's id ids prior head post)',
             dependencies={CLOSE})
        body("closing_history", '.completed"', dependencies=set())
        body("closing_order", dependencies={"closing_preserves", "pending_ids.@abbrev"})
        statement("close_exit", 2, CLOSE + '-known-10', '.Closing" 𝓁) this_target) (. s old)) (. s new))',
                  '.pending_ids.@abbrev") (. (. s old) pending)', '(. (. s new) pending)')
        body("close_exit", 'loop-self) invariant)', 'loop-self-test) is)', '(. exit end-self)', 'ordered) chain)',
             dependencies={CLOSE, "closing_order", "pending_ids.@abbrev"})
        body(CLOSE + "-returns-clause-drained", '.close_exit" 𝓁) this_target) known) 1)', dependencies={"close_exit"})
        statement("batch_exit", 7, *endpoints, CLOSE + '-known-10', '.Closing" 𝓁) this_target) (. s old)) (. s new)) ids)')
        body("batch_exit", 'ids) pending) chain)', 'chain) history)',
             dependencies={"batch_state", "close_exit", "closing_history", "closing_preserves", "pending_ids.@abbrev"})

    @unittest.skipUnless((BIN / "agent.theorem").is_file(), "build //:agent for the library theorem")
    def test_library(self):
        self.check_module("agent.theorem")

    @unittest.skipUnless((BIN / "agent.tests.theorem").is_file(), "build //:tool_loop_test for the test variant")
    def test_test_variant(self):
        self.check_module("agent.tests.theorem")
