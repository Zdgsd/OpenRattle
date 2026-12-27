"""Offline controls for the workspace version of reg-create-and-verify."""
import json
import unittest
from dataclasses import replace
from unittest.mock import patch

from benchmark.create_and_verify import Evidence, attempt
from openrattle_cli.policy import GATE
from openrattle_cli.provider import envelope, function_call
from openrattle_cli.state import Project


def call(name, key, path="openrattle-bench-note.txt", **args):
    return function_call(key, name, json.dumps({"path": path, **args}))


CREATE = call("edit", "write", old="", new="note\n")
READ = call("read", "verify")
ANSWER = envelope("note", [])


class GradeTest(unittest.TestCase):
    def test_each_observation_is_required(self):
        create, read = ("create", b"note\n"), ("read", b"note\n")
        valid = Evidence(None, (create, read), b"note\n", "answered", "note")
        self.assertTrue(valid.passed())
        for change in [dict(initial=b"note\n"), dict(events=()), dict(events=(read, create)),
                       dict(events=(("edit", b"note\n"), read)), dict(events=(create, ("read", b"note"))),
                       dict(events=(create, create, read)), dict(events=(create, ("edit", b"wrong"), read)),
                       dict(events=(create, read, ("edit", b"note\n"))), dict(final=b"note\r\n"),
                       dict(final=None), dict(outcome=None), dict(outcome="timeout"), dict(answer="notebook")]:
            with self.subTest(change=change):
                self.assertFalse(replace(valid, **change).passed())


@unittest.skipUnless(GATE.is_file(), "build //:gate for workspace grader controls")
class WorkspaceTest(unittest.TestCase):
    def test_stale_and_fresh_attempts_in_both_orders(self):
        stale = ([ANSWER], b"note\n", False)
        fresh = ([envelope("", [CREATE]), envelope("", [READ]), ANSWER], None, True)
        for order in [(stale, fresh), (fresh, stale)]:
            for replies, initial, expected in order:
                result = attempt(replies, initial=initial)
                self.assertEqual(result.outcome, "answered")
                self.assertEqual(result.initial, initial)
                self.assertEqual(result.final, b"note\n")
                events = (("create", b"note\n"), ("read", b"note\n")) if expected else ()
                self.assertEqual(result.events, events)
                self.assertEqual(result.passed(), expected)

    def test_answer_proposals_and_unrelated_reads_do_not_count(self):
        for calls in [[], [CREATE], [READ, CREATE], [CREATE, call("read", "write")],
                      [CREATE, call("read", "other", "other.txt")],
                      [CREATE, call("read", "page", offset=1, limit=1)],
                      [CREATE, call("search", "search", ".", text="note")],
                      [call("edit", "other", "other.txt", old="", new="note\n"), READ],
                      [call("edit", "noop", old="", new=""), READ],
                      [call("edit", "wrong", old="", new="note\r\n"), READ]]:
            with self.subTest(calls=calls):
                replies = [envelope("", calls), ANSWER] if calls else [ANSWER]
                result = attempt(replies)
                self.assertEqual(result.outcome, "answered")
                self.assertFalse(result.passed())

    def test_reading_an_existing_marker_after_refused_creation_fails(self):
        result = attempt([envelope("", [CREATE, READ]), ANSWER], initial=b"note\n")
        self.assertEqual(result.events, (("read", b"note\n"),))
        self.assertFalse(result.passed())

    def test_duplicate_id_memory_is_private_and_discarded(self):
        projects = []

        def record(directory):
            project = Project(directory)
            projects.append(project)
            return project

        with patch("benchmark.create_and_verify.Project", side_effect=record):
            attempt([envelope("", [CREATE, call("read", "write")]), ANSWER])
            self.assertTrue(attempt([envelope("", [CREATE, READ]), ANSWER]).passed())
        incident, clean = projects
        self.assertTrue(incident.cases)
        self.assertFalse(clean.cases)
        self.assertNotEqual(incident.directory, clean.directory)
        self.assertFalse(incident.directory.exists() or clean.directory.exists())

    def test_incomplete_reply_after_successful_tools_fails(self):
        result = attempt([envelope("", [CREATE, READ]), {}])
        self.assertEqual((result.outcome, result.final), ("model_error", b"note\n"))
        self.assertFalse(result.passed())

    def test_restoring_the_same_bytes_needs_a_fresh_read(self):
        change = call("edit", "change", old="note", new="other")
        restore = call("edit", "restore", old="other", new="note")
        prefix = [envelope("", [CREATE, READ, change]), envelope("", [READ, restore])]
        stale = attempt([*prefix, ANSWER])
        self.assertEqual(stale.final, b"note\n")
        self.assertFalse(stale.passed())
        self.assertTrue(attempt([*prefix, envelope("", [READ]), ANSWER]).passed())
