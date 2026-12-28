"""Use private fake homes. No network or changes to the developer's launcher."""
import hashlib
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from openrattle_cli.policy import GATE, ROOT


class InstallerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / 'a home'
        self.home.mkdir()
        self.env = {'PATH': '/usr/bin:/bin', 'HOME': str(self.home), 'LANG': 'C.UTF-8'}
        self.launcher = self.home / '.local/bin/openrattle'

    def run_cli(self, *args):
        return subprocess.run(args, env=self.env, cwd=self.home, capture_output=True,
                              text=True, timeout=30)

    def install(self):
        return self.run_cli(sys.executable, '-IB', ROOT / 'install.py', '--from-build')

    @unittest.skipUnless(GATE.is_file(), 'build //:gate for the installation test')
    def test_install_twice_from_build_is_standalone_and_preserves_user_files(self):
        for _ in range(2):
            result = self.install()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('PATH', result.stdout)
            self.assertTrue(self.launcher.is_symlink())
            self.assertTrue(self.launcher.resolve().is_relative_to(self.home))
            self.assertIn('Final banner: Welcome, Jo!', self.run_cli(self.launcher, '--demo').stdout)
        self.assertFalse((self.home / '.local/state').exists())
        self.assertFalse((self.launcher.resolve().parent / 'benchmark/results').exists())
        self.assertIn('Native gate', self.run_cli(self.launcher, '--doctor').stdout)
        notice = self.launcher.resolve().parent / 'notices/opencode/LICENSE'
        self.assertIn('Copyright (c) 2025 opencode', notice.read_text())
        self.assertEqual(notice.read_bytes(), (ROOT / 'notices/opencode/LICENSE').read_bytes())
        self.assertEqual((self.launcher.resolve().parent / 'notices/skills.txt').read_bytes(),
                         (ROOT / 'notices/skills.txt').read_bytes())

    def test_never_overwrites_unrelated_executable_or_link(self):
        self.launcher.parent.mkdir(parents=True)
        self.launcher.write_text('keep')
        for _ in range(2):
            result = self.install()
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('existing launcher', result.stderr)
            self.assertEqual(self.launcher.read_text(), 'keep')
            if not self.launcher.is_symlink():
                other = self.home / 'other'
                self.launcher.rename(other)
                self.launcher.symlink_to(other)

    def test_staging_uses_an_explicit_file_list(self):
        spec = importlib.util.spec_from_file_location('installer', ROOT / 'install.py')
        assert spec and spec.loader
        installer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(installer)
        modules = {str(p.relative_to(ROOT)) for p in (ROOT / 'openrattle_cli').glob('*.py')}
        self.assertTrue(modules.issubset(installer.APP))
        self.assertNotIn('openrattle_cli/local_settings.py', installer.APP)
        self.assertFalse(any('results/' in str(name) for name in installer.APP))

    def test_bad_offline_archive_cannot_run_or_change_the_launcher(self):
        archive = self.home / 'broken.pyz'
        for name in ('openrattle', '../escape'):
            with zipfile.ZipFile(archive, 'w') as z:
                z.write(ROOT / 'install.py', '__main__.py')
                names = ('runtime/antt/bin/antt', 'runtime/gate')
                for file in names:
                    z.writestr(file, b'expected')
                z.writestr('SHA256SUMS', ''.join(hashlib.sha256(b'expected').hexdigest() + f'  {n}\n'
                                                 for n in (name, *names)))
                z.writestr(name, b'changed')
            result = self.run_cli(sys.executable, '-IB', archive)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn('Traceback', result.stderr)
            self.assertIn('Install stopped', result.stderr)
            self.assertIn('SHA256SUMS' if name == 'openrattle' else 'Invalid archive path', result.stderr)
            self.assertFalse(os.path.lexists(self.launcher))
            self.assertFalse((self.home / 'escape').exists())

    def test_doctor_needs_no_project_and_discloses_no_credentials(self):
        self.env['OPENRATTLE_KEY'] = 'fixture-only'
        self.env['OPENRATTLE_URL'] = 'https://example.org/private-path'
        result = self.run_cli(ROOT / 'openrattle', '--doctor')
        self.assertIn('Native gate', result.stdout)
        self.assertIn('Bubblewrap', result.stdout)
        self.assertNotIn('fixture-only', result.stdout + result.stderr)
        self.assertNotIn('private-path', result.stdout + result.stderr)
        self.assertFalse((self.home / '.local').exists())


if __name__ == '__main__':
    unittest.main()
