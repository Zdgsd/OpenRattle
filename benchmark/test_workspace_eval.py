"""Controls for the M0 workspace calibration. Never contact a model in tests."""
import hashlib
import io
import json
import os
import signal
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from benchmark import workspace_eval as bench
from openrattle_cli import runner
from openrattle_cli.policy import GATE
from openrattle_cli.provider import envelope, function_call


class ModelTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, OPENRATTLE_MODEL="qwen4-35b", OPENRATTLE_KEY="")
        env.start()
        self.addCleanup(env.stop)
        self.weights = Path(temp.name) / "qwen4-35b.gguf"
        self.weights.write_bytes(b"synthetic model fixture")
        self.pin = {"model": "qwen4-35b", "revision": "a" * 40,
                    "sha256": hashlib.sha256(self.weights.read_bytes()).hexdigest()}
        self.props = {"model_path": str(self.weights), "model_alias": "qwen4-35b",
                      "chat_template": "fixture", "build_info": "fixture"}

    def test_matching_alias_and_filename_are_insufficient(self):
        with patch.object(bench, "check_model", return_value=self.props), patch.object(bench, "post") as post:
            for pin in [self.pin | {"model": "other"}, self.pin | {"revision": "main"},
                        self.pin | {"sha256": "0" * 64}, {}, self.pin | {"extra": True}]:
                with self.subTest(pin=pin), self.assertRaises(ValueError):
                    bench.LocalModel("http://localhost:8080", self.weights, pin)
            other = self.weights.parent / "other"
            other.mkdir()
            copy = other / self.weights.name
            copy.write_bytes(self.weights.read_bytes())
            with self.assertRaisesRegex(ValueError, "path"):
                bench.LocalModel("http://localhost:8080", copy, self.pin)
            post.assert_not_called()

    def test_file_replacement_before_a_request_stops_inference(self):
        with patch.object(bench, "check_model", return_value=self.props), patch.object(bench, "post") as post:
            model = bench.LocalModel("http://localhost:8080", self.weights, self.pin)
            self.weights.write_bytes(b"another file")
            with self.assertRaisesRegex(RuntimeError, "changed"):
                model([], 9)
            post.assert_not_called()

    def test_server_drift_and_wrong_response_model_stop_the_series(self):
        with patch.object(bench, "check_model", return_value=self.props) as props, patch.object(bench, "post") as post:
            model = bench.LocalModel("http://localhost:8080", self.weights, self.pin)
            reply = envelope("done", []) | {"model": "qwen4-35b"}
            post.return_value = reply
            self.assertEqual(model([], 42), reply)
            payload = post.call_args.args[-1]
            self.assertEqual((payload["model"], payload["seed"]), ("qwen4-35b", 42))
            post.return_value = reply | {"model": "other"}
            with self.assertRaisesRegex(RuntimeError, "response model"):
                model([], 42)
            props.return_value = self.props | {"chat_template": "changed"}
            with self.assertRaisesRegex(RuntimeError, "changed"):
                model([], 42)
            self.assertEqual(post.call_count, 2)

    def test_alternate_model_never_contacts_server(self):
        with patch.dict(os.environ, OPENRATTLE_MODEL="other"), patch.object(bench, "check_model") as server:
            with self.assertRaisesRegex(ValueError, "qwen4"):
                bench.LocalModel("http://localhost:8080", self.weights, self.pin)
            server.assert_not_called()

    def test_per_request_tools_do_not_change_default_calibration(self):
        with patch.object(bench, "check_model", return_value=self.props), patch.object(bench, "post") as post:
            model = bench.LocalModel("http://localhost:8080", self.weights, self.pin)
            post.return_value = envelope("done", []) | {"model": "qwen4-35b"}
            model([], 1, tools=[{"fixture": True}])
            self.assertEqual(post.call_args.args[-1]["tools"], [{"fixture": True}])
            model([], 1)
            self.assertEqual(post.call_args.args[-1]["tools"], bench.TOOLS)

    def test_container_alias_is_explicit_and_both_weights_are_pinned(self):
        base, alias = "http://localhost:8080", "qwythos-35b"
        draft = self.weights.with_name("draft.gguf")
        draft.write_bytes(b"fixture draft")
        pin = self.pin | {"draft_sha256": bench.digest(draft.read_bytes())}
        directory = Path("/models")
        props = self.props | {"model_alias": alias, "model_path": str(directory / self.weights.name)}
        with patch("http.client.HTTPConnection") as http, patch.object(bench, "post") as post:
            response = http.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = json.dumps(props).encode()
            with self.assertRaisesRegex(ValueError, "alias"):
                bench.LocalModel(base, self.weights, pin, draft=draft, server_dir=directory)
            with self.assertRaisesRegex(ValueError, "path"):
                bench.LocalModel(base, self.weights, pin, draft=draft, alias=alias, server_dir=Path("/other"))
            with self.assertRaisesRegex(ValueError, "pin"):
                bench.LocalModel(base, self.weights, pin, alias=alias, server_dir=directory)
            with self.assertRaisesRegex(ValueError, "digest"):
                bench.LocalModel(base, self.weights, pin | {"draft_sha256": "0" * 64},
                                 draft=draft, alias=alias, server_dir=directory)
            post.assert_not_called()
            model = bench.LocalModel(base, self.weights, pin, draft=draft, alias=alias, server_dir=directory)
            post.return_value = envelope("done", []) | {"model": alias}
            model([], 42)
            self.assertEqual(post.call_args.args[-1]["model"], "qwen4-35b")
            self.assertEqual(model.record["model"], "qwen4-35b")
            self.assertEqual(model.record["server_alias"], alias)
            self.assertEqual(model.record["draft_sha256"], pin["draft_sha256"])
            self.assertNotIn(str(draft.parent), json.dumps(model.record))
            draft.write_bytes(b"changed")
            with self.assertRaisesRegex(RuntimeError, "changed"):
                model([], 42)
            post.assert_called_once()

    def test_cli_refuses_incomplete_pin_and_digest_before_inference(self):
        folder = self.weights.parent
        out = folder / "series"
        for flags in [[], ["--weights", str(self.weights), "--draft", str(folder / "draft.gguf"), "--skill", "unused"]]:
            with patch("sys.argv", ["calibrate", "--out", str(out), "--live", *flags]), \
                    patch.object(bench, "check_model", return_value=self.props), \
                    patch.object(bench, "post") as post, redirect_stderr(io.StringIO()) as log, self.assertRaises(SystemExit):
                bench.main()
            self.assertIn("digest" if flags else "requires", log.getvalue())
            post.assert_not_called()
            self.assertFalse(out.exists())


class AccountingTests(unittest.TestCase):
    def test_partial_or_invalid_usage_cannot_earn_token_savings(self):
        good = {"prompt_tokens": 9, "completion_tokens": 1, "total_tokens": 10,
                "prompt_tokens_details": {"cached_tokens": 4}}
        self.assertEqual(bench.usage(good), {"input": 9, "output": 1, "cached": 4})
        for observation in [None, {}, good | {"prompt_tokens": -1}, good | {"completion_tokens": True},
                            good | {"total_tokens": 8}, good | {"prompt_tokens_details": "invalid"},
                            good | {"prompt_tokens_details": {"cached_tokens": 10}}]:
            self.assertIsNone(bench.usage(observation))
        def row(arm, passed, tokens):
            return {"arm": arm, "passed": passed, "tokens": tokens, "seconds": 1, "provider_seconds": 1,
                    "usage": [{"input": tokens - 1, "output": 1, "cached": 0}]}

        rows = [row("stock", True, 30), row("stock", False, 10), row("compact", False, 12)]
        report = bench.summarize(rows)
        self.assertEqual(report["stock"]["tokens_per_pass"], 40)
        self.assertIsNone(report["compact"]["tokens_per_pass"])
        rows.append(row("compact", True, 18))
        self.assertEqual(bench.summarize(rows)["compact"]["savings_pct_vs_stock"], 25)
        rows[1]["tokens"] = None
        self.assertIsNone(bench.summarize(rows)["stock"]["tokens_per_pass"])
        self.assertIsNone(bench.summarize(rows)["compact"]["savings_pct_vs_stock"])

    def test_throughput_uses_total_provider_time_and_complete_counts(self):
        rows = [{"arm": "stock", "passed": True, "tokens": 10, "seconds": 5, "provider_seconds": secs,
                 "usage": [{"input": 6, "output": 4, "cached": None}]} for secs in (1, 3)]
        metrics = bench.summarize(rows)["stock"]
        self.assertEqual((metrics["input"], metrics["output"], metrics["output_tok_s"]), (12, 8, 2))
        self.assertIsNone(metrics["cached"])
        self.assertEqual(metrics["median_seconds"], 5)
        rows[1]["tokens"] = None
        rows[1]["usage"] = [None]
        self.assertIsNone(bench.summarize(rows)["stock"]["output_tok_s"])

    def test_missing_sandbox_blocks_before_model_or_output(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(runner, "BWRAP", Path(tmp) / "absent"):
            out = Path(tmp) / "output"
            model = Mock()
            with self.assertRaisesRegex(ValueError, "Bubblewrap"):
                bench.run(out, model, "full text")
            model.assert_not_called()
            self.assertFalse(out.exists())


@unittest.skipUnless(GATE.is_file(), "build //:gate for native workspace calibration")
class AttemptTests(unittest.TestCase):
    def test_hard_timeout_after_edit_keeps_known_usage_and_drops_the_total(self):
        task = bench.TASKS[0]
        script = bench.scripted(task)
        replies = iter([script([], 1), script([], 1)])
        previous = signal.getsignal(signal.SIGALRM)

        def stop(messages, seed):
            if len(messages) == 6:
                signal.raise_signal(signal.SIGALRM)
            return next(replies) | {"usage": {"prompt_tokens": 5, "completion_tokens": 3, "total_tokens": 8}}

        sessions = []

        class RecordedSession(bench.Session):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                sessions.append(self)

        with patch.object(bench, "probe") as grade, patch.object(bench, "Session", RecordedSession):
            row = bench.attempt(task, "stock", 1, stop)
            grade.assert_not_called()
        self.assertEqual((row["outcome"], row["candidate"], row["edits"]), ("timeout", task.fixed, 1))
        self.assertEqual([u and u["input"] for u in row["usage"]], [5, 5, None])
        self.assertIsNone(row["tokens"])
        self.assertFalse(row["passed"])
        self.assertEqual(signal.getsignal(signal.SIGALRM), previous)
        session, = sessions
        journal = session.workspace.journal
        end = journal.requests[-1]["end"]
        self.assertIsNone(end["tokens"])
        self.assertEqual(end["inference"]["stop"], "timeout")
        self.assertEqual(end["inference"]["phases"][-1]["outcome"], "timeout")
        journal.check()

    def test_paired_requests_only_vary_guidance_without_repeating_it(self):
        task = bench.TASKS[0]
        transcripts = {}
        for arm in ("stock", "compact", "full"):
            read = function_call("r", "list", '{"path":"."}')
            replies = [envelope("", [read]), envelope("done", [])]
            usage = {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7}
            model = Mock(side_effect=[r | {"usage": usage} for r in replies])
            row = bench.attempt(task, arm, 2, model, "extra guidance")
            self.assertEqual((row["tokens"], row["passed"]), (14, False))
            self.assertEqual([call.args[1] for call in model.call_args_list], [bench.SEED + 2] * 2)
            final = model.call_args.args[0]
            self.assertEqual(json.loads(final[-1]["content"]), ["solution.py", "test_public.py"])
            transcripts[arm] = final
        self.assertEqual(transcripts["full"][1:], transcripts["compact"][1:])
        self.assertEqual(transcripts["stock"][1:], transcripts["compact"][1:])
        stock = transcripts["stock"][0]["content"]
        self.assertEqual(transcripts["full"][0]["content"], stock + "\nextra guidance")
        self.assertIn("smallest complete", transcripts["compact"][0]["content"])

    def test_no_action_noop_and_timeout_cannot_pass(self):
        task = bench.TASKS[0]
        for mode in ["answer", "restore", "timeout"]:
            with self.subTest(mode=mode), patch.object(bench, "probe") as grade:
                script = []
                for i, text in enumerate([task.fixed, task.source] if mode == "restore" else []):
                    old = task.fixed if i else task.source
                    script.extend([envelope("", [function_call("r", "read", '{"path":"solution.py"}')]),
                                   envelope("", [function_call("e", "edit", json.dumps(
                                       {"path": "solution.py", "old": old, "new": text}))])])
                script.append(TimeoutError() if mode == "timeout" else envelope("done", []))
                record = bench.attempt(task, "stock", 1, Mock(side_effect=script))
                self.assertEqual(record["outcome"], "timeout" if mode == "timeout" else "answered")
                self.assertIsNone(record["tokens"])
                self.assertFalse(record["passed"])
                grade.assert_not_called()

    def test_project_and_grader_files_are_not_editable(self):
        for path in ("test_public.py", "test_probe.py", "new.py", "../project.json"):
            with self.subTest(path=path):
                edit = function_call("e", "edit", json.dumps({"path": path, "old": "", "new": "test"}))
                reply = Mock(side_effect=[envelope("", [edit]), envelope("done", [])])
                row = bench.attempt(bench.TASKS[0], "compact", 1, reply)
                self.assertEqual(row["edits"], 0)
                self.assertFalse(row["passed"])
        read = function_call("r", "read", '{"path":"test_public.py"}')
        edit = function_call("e", "edit", json.dumps({"path": "test_public.py", "old": "assertEqual", "new": "skip"}))
        reply = Mock(side_effect=[envelope("", [read, edit]), envelope("done", [])])
        self.assertFalse(bench.attempt(bench.TASKS[0], "stock", 1, reply)["passed"])
        self.assertIn("Only edits to solution.py", reply.call_args.args[0][-1]["content"])


@unittest.skipUnless(GATE.is_file() and os.environ.get("OPENRATTLE_TEST_BWRAP"),
                     "build //:gate and set OPENRATTLE_TEST_BWRAP for isolated grading")
class GradingTests(unittest.TestCase):
    def setUp(self):
        sandbox = patch.object(runner, "BWRAP", Path(os.environ["OPENRATTLE_TEST_BWRAP"]))
        sandbox.start()
        self.addCleanup(sandbox.stop)

    def test_oracle_rejects_original_regressions_and_false_test_output(self):
        for task in bench.TASKS:
            self.assertEqual(bench.probe(task, task.source), "mismatch")
            self.assertEqual(bench.probe(task, task.fixed), "pass")
            self.assertNotEqual(bench.probe(task, 'print("OK")\n'), "pass")
        alternative = "def solve(x, low, high):\n    return max(low, min(x, high))\n"
        self.assertEqual(bench.probe(bench.TASKS[0], alternative), "pass")
        wrong_type = "def solve(values, size):\n    return [tuple(values[i:i+size]) for i in range(0, len(values), size)]\n"
        self.assertNotEqual(bench.probe(bench.TASKS[2], wrong_type), "pass")

    def test_three_arm_accounting_with_a_local_stub_and_a_partial_response(self):
        # All messages are scripted; exercise live accounting without contacting any server.
        model = Mock()
        model.record = json.loads(bench.PIN.read_bytes()) | {"server_alias": "qwen4-35b", "build": "fixture"}
        task = bench.TASKS[0]
        script = None

        def answer(messages, seed):
            nonlocal script
            if len(messages) == 2:
                script = bench.scripted(task)
            assert script is not None
            if "full guidance" in messages[0]["content"] and len(messages) == 6:
                raise TimeoutError
            return script(messages, seed) | {"usage": {"prompt_tokens": 6, "completion_tokens": 4, "total_tokens": 10}}

        model.side_effect = answer
        with tempfile.TemporaryDirectory() as tmp, patch.object(bench, "TASKS", (task,)), \
                patch.object(bench, "upstream_skill", return_value="full guidance"):
            out = Path(tmp) / "series"
            result = bench.run(out, model, Path("fixture"))
            self.assertEqual(result["stock"]["tokens_per_pass"], 40)
            self.assertEqual(result["stock"]["output"], 16 * bench.REPS)
            self.assertEqual(result["compact"]["savings_pct_vs_stock"], 0)
            self.assertEqual(result["full"]["timeouts"], bench.REPS)
            self.assertIsNone(result["full"]["savings_pct_vs_stock"])
            self.assertEqual(result, bench.regrade(out))
            model.check.assert_called_once()
            manifest = json.loads((out / "manifest.json").read_text())
            manifest["model"]["model"] = "other"
            (out / "manifest.json").write_text(json.dumps(manifest))
            summary = json.loads((out / "summary.json").read_text())
            summary["manifest_sha256"] = bench.digest((out / "manifest.json").read_bytes())
            (out / "summary.json").write_text(json.dumps(summary))
            with self.assertRaisesRegex(ValueError, "model"):
                bench.regrade(out)

    def test_scripted_cli_fails_if_the_grading_control_is_broken(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(bench, "probe", return_value="pass"), \
                patch("sys.argv", ["calibrate", "--out", str(Path(tmp) / "series")]), \
                redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as error:
            bench.main()
        self.assertEqual(error.exception.code, 2)

    def test_scripted_series_is_private_reproducible_and_regradable(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(bench, "post") as post, \
                patch.object(bench, "check_model") as props:
            out = Path(tmp) / "trial"
            result = bench.run(out)
            self.assertEqual(out.stat().st_mode & 0o777, 0o700)
            self.assertEqual(result, bench.regrade(out))
            manifest = json.loads((out / "manifest.json").read_text())
            self.assertEqual(manifest["mode"], "scripted")
            self.assertIsNone(manifest["model"])
            self.assertEqual(set(result), {"stock", "compact"})
            for arm in result.values():
                self.assertEqual(arm["passed"], len(bench.TASKS) * bench.REPS)
                self.assertIsNone(arm["tokens_per_pass"])
            with self.assertRaises(FileExistsError):
                bench.run(out)
            post.assert_not_called()
            props.assert_not_called()
            path = out / "records.jsonl"
            rows = path.read_text().splitlines()
            path.write_text("\n".join(rows[:-1]))
            with self.assertRaises(ValueError):
                bench.regrade(out)
            changed = json.loads(rows[0]) | {"candidate": "pass"}
            path.write_text("\n".join([json.dumps(changed), *rows[1:]]))
            with self.assertRaises(ValueError):
                bench.regrade(out)

            # Even a rewritten digest must not let impossible usage or a bad result pass.
            summary = json.loads((out / "summary.json").read_text())
            for fields, error in [({"tokens": 0}, "usage"),
                                  ({"candidate": "pass", "candidate_sha256": bench.digest(b"pass")}, "grade")]:
                changed = json.loads(rows[0]) | fields
                path.write_text("\n".join([json.dumps(changed), *rows[1:]]))
                summary["records_sha256"] = bench.digest(path.read_bytes())
                (out / "summary.json").write_text(json.dumps(summary))
                with self.subTest(fields=fields), self.assertRaisesRegex(ValueError, error):
                    bench.regrade(out)
