"""Synthetic files are only hashed. Both fixed projects run only in the sandbox."""
import json
import os
import tempfile
import unittest
from itertools import product
from pathlib import Path
from unittest.mock import patch

from benchmark import recipe_inputs as inputs
from openrattle_cli import journal, runner


MOUNTS = ["/usr/bin", "/usr/lib", "/usr/lib64", "/dev/null", "/work"]
LIBRARY = "/usr/lib/x86_64-linux-gnu/libsqlite3.so.0.8.6"
SQLITE_CACHE = "/usr/lib/python3.10/sqlite3/__pycache__/dbapi2.cpython-310.pyc"


class DependencyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.source, self.cache, self.link = (root / name for name in ("dep.py", "dep.pyc", "alias"))
        self.source.write_bytes(b"source A")
        self.cache.write_bytes(b"cached A")
        self.link.symlink_to(self.source.name)
        tool = root / "binary"
        tool.write_bytes(b"same executable")
        self.tool = tool
        tool.chmod(0o700)
        self.paths = (self.source, self.cache)
        self.links = {self.link: self.source.name}
        self.layout = self.mock(patch.object(inputs, "_layout", return_value=(self.paths, self.links)))
        self.mock(patch.multiple(runner, BWRAP=tool, PRLIMIT=tool, RECIPE=(str(tool), *runner.RECIPE[1:]),
                                 PROBE=(str(tool), *runner.PROBE[1:])))
        self.mock(patch.object(runner, "sandbox", side_effect=AssertionError("recheck launched code")))
        self.clock = self.mock(patch.object(journal, "clock", return_value=9))

    def mock(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def test_same_executable_same_size_and_mtime_changed_dependency(self):
        for probe in (False, True):
            before = inputs.inventory(probe=probe)
            self.assertIsNotNone(before)
            self.assertTrue(inputs.recheck(before, 10, probe=probe))
            self.assertFalse(inputs.recheck(before, 10, probe=not probe))
            for path in self.paths:
                with self.subTest(probe=probe, file=path.name):
                    executable_only = runner.recipe_id(probe=probe)
                    old, info = path.read_bytes(), path.stat()
                    path.write_bytes(old[:-1] + b"B")
                    os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns))
                    self.assertEqual(runner.recipe_id(probe=probe), executable_only)
                    self.assertFalse(inputs.recheck(before, 10, probe=probe))
                    self.assertTrue(inputs.recheck(inputs.inventory(probe=probe), 10, probe=probe))
                    path.write_bytes(old)

    def test_sqlite_cache_and_library_drift_only_expire_the_second_project(self):
        extra = tuple(self.source.with_name(Path(name).name) for name in (SQLITE_CACHE, LIBRARY))
        for path in extra:
            path.write_bytes(b"original")
        self.layout.side_effect = lambda probe, sqlite=False: (self.paths + (extra if sqlite else ()), self.links)
        for probe in (False, True):
            baseline = inputs.inventory(probe=probe)
            reviewed = inputs.inventory(probe=probe, sqlite=True)
            self.assertTrue(inputs.recheck(reviewed, 10, probe=probe, sqlite=True))
            self.assertFalse(inputs.recheck(baseline, 10, probe=probe, sqlite=True))
            for path in extra:
                with self.subTest(probe=probe, path=path.name):
                    info = path.stat()
                    path.write_bytes(b"modified")
                    os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns))
                    self.assertTrue(inputs.recheck(baseline, 10, probe=probe))
                    self.assertFalse(inputs.recheck(reviewed, 10, probe=probe, sqlite=True))
                    path.write_bytes(b"original")

    def test_missing_inventory_never_matches_even_when_both_are_missing(self):
        before = inputs.inventory()
        self.source.unlink()
        self.assertIsNone(inputs.inventory())
        self.assertFalse(inputs.recheck(before, 10))
        self.assertFalse(inputs.recheck(None, 10))
        self.source.symlink_to(self.cache)
        self.assertIsNone(inputs.inventory())
        self.source.unlink()
        os.mkfifo(self.source)
        self.assertIsNone(inputs.inventory())

    def test_missing_inventory_or_drift_withholds_timings(self):
        with patch.object(inputs, "observe") as observe, patch.object(inputs, "inventory", return_value=None):
            with self.assertRaisesRegex(ValueError, "unavailable"):
                inputs.measure()
            observe.assert_not_called()
        with patch.object(inputs, "observe", side_effect=lambda **_: self.cache.unlink()):
            with self.assertRaisesRegex(ValueError, "changed"):
                inputs.measure()

    def test_shared_cache_drift_between_projects_invalidates_the_comparison(self):
        def layout(probe, sqlite):
            if sqlite and self.cache.read_bytes() == b"cached A":
                self.cache.write_bytes(b"cached B")
            return self.paths, self.links

        self.layout.side_effect = layout
        with patch.object(inputs, "observe", return_value={"origins": []}), self.assertRaisesRegex(ValueError, "changed"):
            inputs.measure()

    def test_projects_must_agree_on_shared_bytes_even_when_each_profile_is_stable(self):
        extra = self.source.with_name("sqlite.py")
        extra.write_bytes(b"extra")

        def layout(probe, sqlite):
            self.cache.write_bytes(b"cached B" if sqlite else b"cached A")
            return self.paths + ((extra,) if sqlite else ()), self.links

        self.layout.side_effect = layout
        with patch.object(inputs, "observe", return_value={"origins": []}) as observe:
            for probe in (False, True):
                with self.subTest(probe=probe), self.assertRaisesRegex(ValueError, "shared inputs changed"):
                    inputs.measure(probe=probe)
            observe.assert_not_called()

    def test_missing_tool_changed_link_and_bounds(self):
        with patch.object(runner, "recipe_id", return_value=None):
            self.assertIsNone(inputs.inventory())
        self.link.unlink()
        self.link.symlink_to(self.cache.name)
        self.assertIsNone(inputs.inventory())
        self.link.unlink()
        self.link.symlink_to(self.source.name)
        with patch.object(inputs, "MAX_BYTES", 15):
            self.assertIsNone(inputs.inventory())
        with patch.object(inputs, "MAX_FILES", 1):
            self.assertIsNone(inputs.inventory())
        self.layout.return_value = (), self.links
        self.assertIsNone(inputs.inventory())

    def test_same_tick_write_while_hashing_another_file_invalidates_the_inventory(self):
        original_open = os.open
        original_stat = Path.lstat
        initial = self.source.stat()

        def change(path, flags):
            if path == self.cache:
                self.source.write_bytes(b"source B")
            return original_open(path, flags)

        def same_tick(path):
            return initial if path == self.source else original_stat(path)

        with patch.object(os, "open", change), patch.object(Path, "lstat", same_tick):
            self.assertIsNone(inputs.inventory())

    def test_expired_before_and_during_recheck_and_missing_clock(self):
        before = inputs.inventory()
        self.assertTrue(inputs.recheck(before, 10))
        self.assertFalse(inputs.recheck(before, 9))
        for end in (10, 11, OSError("clock")):
            self.clock.side_effect = [9, end]
            self.assertFalse(inputs.recheck(before, 10))

    def test_tool_or_link_drift_during_second_sample(self):
        original = inputs._contents
        for change in (self.tool, self.link):
            with self.subTest(change=change.name):
                before = inputs.inventory()
                self.assertIsNotNone(before)

                def second_sample(entries):
                    if read.call_count == 2:
                        if change == self.link:
                            change.unlink()
                            change.symlink_to(self.cache.name)
                        else:
                            change.write_bytes(b"next executable")
                    return original(entries)

                with patch.object(inputs, "_contents", side_effect=second_sample) as read:
                    self.assertFalse(inputs.recheck(before, 10))

    def test_timings_require_positive_intervals(self):
        with patch.object(inputs, "observe"), patch.object(inputs, "perf_counter_ns", return_value=1):
            with self.assertRaisesRegex(ValueError, "duration"):
                inputs.measure()

    def test_timings_require_a_final_fresh_sample(self):
        for probe in (False, True):
            for change in ("replace", "delete", "expire", "clock_error"):
                self.source.write_bytes(b"source A")
                self.clock.side_effect = None
                self.clock.return_value = 9

                def tick():
                    if timer.call_count == 47:  # start of the final executable-only timing
                        if change == "replace":
                            self.source.write_bytes(b"source B")
                        elif change == "delete":
                            self.source.unlink()
                        elif change == "expire":
                            self.clock.return_value = 9 + journal.WINDOW_NS
                        else:
                            self.clock.side_effect = OSError("clock")
                    return timer.call_count

                with self.subTest(change=change, probe=probe), patch.object(inputs, "observe"), \
                        patch.object(inputs, "perf_counter_ns", side_effect=tick) as timer:
                    with self.assertRaisesRegex(ValueError, "changed"):
                        inputs.measure(probe=probe)
                    self.assertEqual(timer.call_count, 48)


class ObservationTests(unittest.TestCase):
    def test_rejects_mismatched_fixture_origin_cache_or_read_only_flag(self):
        with patch.object(runner, "BWRAP", inputs.BWRAP), patch.object(runner, "sandbox") as launch:
            for probe, sqlite in product((False, True), repeat=2):
                report = "[1]\n" if probe else ".\n" + "-" * 70 + "\nRan 1 test in 0.001s\n\nOK\n"
                facts = inputs._expected(probe, sqlite)
                launch.return_value = (0, json.dumps(facts, sort_keys=True) + "\n" + report)
                self.assertEqual(inputs.observe(probe=probe, sqlite=sqlite), facts)
                with self.assertRaisesRegex(ValueError, "unexpected"):
                    inputs.observe(probe=probe, sqlite=not sqlite)
                origin = "/usr/lib/python3.10/" + ("sqlite3/dbapi2.py" if sqlite else "codecs.py")
                for change in ({"origins": sorted((set(facts["origins"]) - {origin}) | {"/work/other.py"})},
                               {"origins": sorted(facts["origins"] + ["/usr/lib/other.py"])},
                               {"caches": facts["caches"] | {origin: "/work/other.pyc"}},
                               {"read_only": facts["read_only"] | {"/usr/lib": False}}):
                    launch.return_value = (0, json.dumps(facts | change, sort_keys=True) + "\n" + report)
                    with self.subTest(probe=probe, sqlite=sqlite, field=next(iter(change))):
                        with self.assertRaisesRegex(ValueError, "unexpected"):
                            inputs.observe(probe=probe, sqlite=sqlite)

    def test_partial_observation_cannot_supply_a_report(self):
        with patch.object(runner, "BWRAP", inputs.BWRAP), patch.object(runner, "sandbox", return_value=(0, "{}\n[1]\n")):
            with self.assertRaisesRegex(ValueError, "unexpected"):
                inputs.observe(probe=True)

    def test_no_alternate_launcher_or_host_fallback(self):
        with patch.object(runner, "BWRAP", Path("/other/bwrap")), patch.object(runner, "sandbox") as launch:
            with self.assertRaises(ValueError):
                inputs.observe(probe=True)
            launch.assert_not_called()

    @unittest.skipUnless(os.environ.get("OPENRATTLE_TEST_BWRAP") == str(inputs.BWRAP), "fixed trusted Bubblewrap required")
    def test_fixed_recipes_have_different_imports_and_complete_paired_timings(self):
        with patch.object(runner, "BWRAP", inputs.BWRAP):
            for probe, origin, absent in ((False, "unittest/loader.py", "json/decoder.py"),
                                          (True, "json/decoder.py", "unittest/loader.py")):
                with self.subTest(probe=probe):
                    row = inputs.measure(probe=probe)
                    self.assertIn("/usr/lib/python3.10/" + origin, row["observed"]["origins"])
                    self.assertNotIn("/usr/lib/python3.10/" + absent, row["covered"])
                    self.assertIn("/usr/lib/x86_64-linux-gnu/libc.so.6", row["covered"])
                    self.assertEqual(row["observed"]["environment"]["PATH"], "/usr/bin")
                    self.assertEqual(row["observed"]["flags"], ["isolated", "dont_write_bytecode", "no_site"])
                    self.assertFalse(row["observed"]["zip_present"])
                    self.assertEqual((len(row["observed"]["origins"]), len(row["covered"]), len(row["links"])),
                                     (26, 60, 7) if probe else (68, 144, 9))
                    second = row["sqlite3"]
                    additions = {"sqlite3/__init__.py", "sqlite3/dbapi2.py", "datetime.py",
                                 "lib-dynload/_sqlite3.cpython-310-x86_64-linux-gnu.so"}
                    if probe:
                        additions.add("collections/abc.py")
                    added = {"/usr/lib/python3.10/" + name for name in additions}
                    self.assertEqual(second["added_origins"], sorted(added))
                    self.assertEqual(set(second["observed"]["origins"]), set(row["observed"]["origins"]) | added)
                    caches = second["observed"]["caches"]
                    self.assertEqual(caches["/usr/lib/python3.10/sqlite3/dbapi2.py"], SQLITE_CACHE)
                    link = {"/usr/lib/x86_64-linux-gnu/libsqlite3.so.0": Path(LIBRARY).name}
                    self.assertEqual(second["links"], row["links"] | link)
                    added_files = added | {caches[p] for p in added if p.endswith(".py")} | {LIBRARY}
                    self.assertEqual(set(second["covered"]), set(row["covered"]) | added_files)
                    self.assertEqual(row["recipe_id"], second["recipe_id"])
                    self.assertNotEqual(row["dependency_id"], second["dependency_id"])
                    for project in (row, second):
                        self.assertEqual(project["read_only_mounts"], MOUNTS)
                        self.assertEqual(project["observed"]["read_only"], dict.fromkeys(["/", *MOUNTS], True))
                        self.assertLessEqual(len(project["covered"]), 160)
                        self.assertLessEqual(project["dependency_bytes"], 16 * 1024 * 1024)
                        self.assertEqual(len(project["pairs_ms"]), 12)
                        self.assertTrue(all(min(pair) > 0 and len(pair) == 2 for pair in project["pairs_ms"]))
