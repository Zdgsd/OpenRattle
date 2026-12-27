"""M4 offline comparison. Only fixed examples and a new disposable Git index."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from benchmark import conformance as lab
from openrattle_cli.workspace import Change, File

PINS = {
    "diff": "cd16653cbee0c8d2fcbf80541656e02c5b9edabf15f641d0d938dacaf110dff5",
    "git": "defee40bd452f42d60b2a2fa6933593f086cc9f5a70475e2118a80c74a22c2d5",
    "walk": "0950fbb542a78641e19323d077a702d75a6fc20cea79eb828e646355f6523fd2",
}


@unittest.skipUnless(os.getenv("BLOOD_SOURCE") and os.getenv("BLOOD_BIN") and os.getenv("BLOOD_CC"),
                     "set the pinned Blood source, toolchain and native compiler")
class ToolComparison(unittest.TestCase):
    def test_blood_diff_and_tracked_files(self):
        source = Path(os.environ["BLOOD_SOURCE"]) / "pkg"
        blood = Path(os.environ["BLOOD_BIN"]).resolve()
        store = blood.parent / "std-store"
        self.assertEqual(lab.sha(blood), lab.PINS["blood"])
        self.assertEqual(lab.tree(store), lab.PINS["std-store"])
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "lab"
            lab.copy_verify(source / "verify", base / "pkg/verify")
            for name, pin in PINS.items():
                folder = base / "pkg" / name
                shutil.copytree(source / name, folder, symlinks=True)
                self.assertFalse(any(p.is_symlink() for p in folder.rglob("*")))
                self.assertEqual(lab.tree(folder), pin)
            (base / "workspace.blood").write_text('Workspace { members: ["pkg/**", "openrattle"] }\n')
            app = base / "openrattle"
            app.mkdir()
            (app / "package.blood").write_text('''Package {
    name: "openrattle-loop"
    src: "."
    deps: [Dep { name: "git", caps: [.Env, .Fs] }, Dep { name: "diff", caps: [], allow_ffi: true }]
    caps: [.Env, .Fs]
    test_caps: [.Env, .Fs]
}''')
            repo = base / "fixture"
            repo.mkdir()

            def git(*args):
                return subprocess.check_output(["/usr/bin/git", *args], cwd=repo, text=True,
                                               env={"HOME": tmp, "GIT_CONFIG_NOSYSTEM": "1"})

            git("init", "-q", "--template=")
            (repo / "dir").mkdir()
            for path in ("alpha", "dir/b b", "dir/c"):
                (repo / path).write_text("before\n")
            git("add", "--", "alpha", "dir")
            (repo / "alpha").write_text("after\n")
            (repo / "untracked").touch()
            original = lab.tree(repo)
            code = ['namespace openrattle.loop', 'test "tracked" {', '    provide { std.sys.Host } {']
            for i, sub in enumerate((".", "dir")):
                expected = git("-C", sub, "ls-files").splitlines()
                # Fixed literals only. The actual temporary directory may contain arbitrary characters.
                self.assertEqual(expected, ["alpha", "dir/b b", "dir/c"] if i == 0 else ["b b", "c"])
                code.append(f'        let files{i} = git.index.tracked_under("fixture/{sub}", git.index.Options.all())?')
                code.append(f'        assert files{i}.len() == {len(expected)}')
                code.extend(f'        assert files{i}[{j}] == "{p}"' for j, p in enumerate(expected))
            code.extend(['    }', '}', 'test "patches" {'])
            for before, after in (("one\ntwo\n", "one\nnew\n"), ("a\r\nb\r\n", "a\r\nc\r\n"),
                                  ("no newline", "changed"), ("", "first\n")):
                change = Change("item", File(before, 0o600), File(after, 0o600))
                patch = change.preview().partition("\n")[2] + "\n"
                code.append(f'    assert diff.apply_unified({json.dumps(before)}, {json.dumps(patch)})?.view_of().eq({json.dumps(after)})')
            code.extend(['    let rejected = try {',
                         '        let _ = diff.apply_unified("wrong\\n", "--- a\\n+++ b\\n@@ -1 +1 @@\\n-x\\n+y\\n")?',
                         '        false', '    } catch { diff.PatchError.Mismatch { .. } => true, _ => ? }',
                         '    assert rejected', '}'])
            (app / "loop_tests.blood").write_text("\n".join(code) + "\n")
            env = {"PATH": "/usr/bin:/bin", "HOME": tmp, "BLOOD_STD_STORE": str(store), "BLOOD_CC": os.environ["BLOOD_CC"],
                   "LD_LIBRARY_PATH": os.environ.get("LD_LIBRARY_PATH", ""),
                   "BLOOD_CACHE_DIR": str(base.parent / "cache"), "BLOOD_NO_VERDICT_CACHE": "1"}
            proc = subprocess.run([blood, "test", "openrattle/", "--engine", "native", "--json"], env=env, cwd=base,
                                  timeout=120, text=True, capture_output=True)
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout[:2500])
            lab.check_report(json.loads(proc.stdout), ["tracked", "patches"], "native")
            self.assertEqual(lab.tree(repo), original)
            for verb in ("check", "lint"):
                subprocess.run([blood, verb, "openrattle/", "--frozen"], cwd=base, env=env, check=True, timeout=90)
