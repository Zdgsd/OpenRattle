#!/usr/bin/env -S python3 -IB
"""Install a private, standalone OpenRattle build. No sudo or shell profile changes."""
import argparse
import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BAZEL = 'https://releases.bazel.build/9.3.1/release/bazel-9.3.1-linux-x86_64'
COMPILER = ('https://github.com/rattle-foundation/rattle/releases/download/'
            'v0.1.0-preview.2/rattle-x86_64-linux.tar.xz')
APP = ('LICENSE', 'notices/opencode/LICENSE', 'notices/skills.txt', 'openrattle', 'docs/WORKSPACE.md',
       'benchmark/__init__.py', 'benchmark/replay.py',
       'benchmark/replay_checks.py', 'benchmark/proof/Lib.antt', 'benchmark/proof/antt-project.json',
       'openrattle_cli/__init__.py', 'openrattle_cli/demo.py', 'openrattle_cli/policy.py',
       'openrattle_cli/provider.py', 'openrattle_cli/render.py', 'openrattle_cli/runner.py',
       'openrattle_cli/session.py', 'openrattle_cli/settings.py', 'openrattle_cli/state.py', 'openrattle_cli/terminal.py',
       'openrattle_cli/dialogs.py', 'openrattle_cli/panels.py', 'openrattle_cli/candidate.py',
       'openrattle_cli/evidence.py', 'openrattle_cli/journal.py', 'openrattle_cli/parallel.py',
       'openrattle_cli/planning.py', 'openrattle_cli/repair.py', 'openrattle_cli/review.py',
       'openrattle_cli/skills.py', 'openrattle_cli/usage.py',
       'openrattle_cli/tui.py', 'openrattle_cli/workspace.py')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def download(url, expected, target, env):
    subprocess.run(['curl', '-q', '-fsSL', '--retry', '2', '--max-time', '300', '--proto', '=https',
                    '--proto-redir', '=https', url, '-o', target], env=env, check=True)
    if digest(target) != expected:
        raise ValueError(f'Incorrect SHA-256 for {target.name}. Download discarded.')


def build(folder):
    """Compile in a disposable layout. setup-rattle-source.sh must not touch existing siblings."""
    env = {'HOME': str(folder), 'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8', 'GIT_TERMINAL_PROMPT': '0',
           'GIT_CONFIG_NOSYSTEM': '1', 'RATTLE_DEST': str(folder / 'deps')}
    missing = [x for x in ('bash', 'git', 'curl', 'gcc', 'g++', 'make', 'patch', 'unzip', 'ld.gold')
               if not shutil.which(x, path=env['PATH'])]
    if missing:
        raise ValueError('Missing build tools: ' + ', '.join(missing) + '. Use the offline installer or install the prerequisites.')
    if 'avx2' not in Path('/proc/cpuinfo').read_text().split():
        raise ValueError('The preview compiler requires AVX2. Use the offline installer instead.')
    print('1/3  Fetching pinned Rattle sources in a temporary directory…', flush=True)
    src = folder / 'src'
    for name in ('src', 'specs', 'proofs', 'tools/rattle-wiring'):
        shutil.copytree(ROOT / name, src / name)
    for name in ('MODULE.bazel', 'BUILD.bazel', 'rattle.toml', 'tools/setup-rattle-source.sh'):
        shutil.copyfile(ROOT / name, src / name)
    subprocess.run(['bash', 'tools/setup-rattle-source.sh'], cwd=src, env=env, check=True, timeout=600,
                   stdout=subprocess.DEVNULL)
    print('2/3  Downloading and checking Bazel 9.3.1 and the community preview compiler…', flush=True)
    bazel, kit = folder / 'bazel', folder / 'compiler.tar.xz'
    download(BAZEL, '7f775b54bbec487efaf0f49ccda1d2ed02cd34f582edfdd6aeeec76e39ef585c', bazel, env)
    download(COMPILER, '66f6d9ab1eab50afab4fb327db193996cc01487e0e582042742ddf9201189d79', kit, env)
    compiler = folder / 'rattle-src/rattle/build/rattle'
    compiler.parent.mkdir(exist_ok=True)
    with tarfile.open(kit, 'r:xz') as archive:
        source = archive.extractfile('rattle-x86_64-linux/rattle')
        if source is None:
            raise ValueError('Missing compiler in the preview archive.')
        with source, compiler.open('xb') as out:
            shutil.copyfileobj(source, out)
    compiler.chmod(0o700)
    bazel.chmod(0o700)
    print('3/3  Building the native decision gate. This may take a few minutes…', flush=True)
    subprocess.run([bazel, '--batch', '--ignore_all_rc_files', 'build', '--lockfile_mode=off', '--jobs=4',
                    '--noshow_progress', f'--sandbox_add_mount_pair={folder}', '//:gate'], cwd=src,
                   env=env, check=True, timeout=1200)
    return src / 'bazel-bin/gate'


def source_install(stage, local):
    with tempfile.TemporaryDirectory(prefix='openrattle-build-') as tmp:
        gate = ROOT / 'bazel-bin/gate' if local else build(Path(tmp))
        if not gate.is_file():
            raise ValueError('Missing bazel-bin/gate. Run install.py without --from-build to build it.')
        (stage / 'bazel-bin').mkdir()
        shutil.copyfile(gate, stage / 'bazel-bin/gate')
    for name in APP:
        (stage / name).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(ROOT / name, stage / name)
    sums = ''.join(f'{digest(f)}  {f.relative_to(stage)}\n' for f in sorted(stage.rglob('*')) if f.is_file())
    (stage / 'SHA256SUMS').write_text(sums)


def unpack(archive, stage):
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            if info.filename == '__main__.py' or info.is_dir():
                continue
            name = Path(info.filename)
            if name.is_absolute() or '..' in name.parts or str(name) != info.filename:
                raise ValueError('Invalid archive path.')
            target = stage / name
            target.parent.mkdir(exist_ok=True, parents=True)
            with z.open(info) as source, target.open('xb') as out:
                shutil.copyfileobj(source, out)
    if not (stage / 'runtime/antt/bin/antt').is_file() or not (stage / 'runtime/gate').is_file():
        raise ValueError('Incomplete offline installer.')


def check_files(stage):
    if any(p.is_symlink() for p in stage.rglob('*')):
        raise ValueError('Unexpected link in the installation.')
    expected = (stage / 'SHA256SUMS').read_text().splitlines()
    files = [p for p in stage.rglob('*') if p.is_file() and p != stage / 'SHA256SUMS']
    if sorted(expected) != sorted(f'{digest(p)}  {p.relative_to(stage)}' for p in files):
        raise ValueError('Installed files do not match SHA256SUMS.')
    for name in ('openrattle', 'runtime/gate', 'runtime/antt/bin/antt', 'runtime/bwrap', 'bazel-bin/gate'):
        if (stage / name).is_file():
            (stage / name).chmod(0o700)
    subprocess.run([stage / 'openrattle', '--demo'], env={'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8'},
                   cwd='/', timeout=150, check=True, stdout=subprocess.DEVNULL)


def install():
    offline = ROOT.is_file()  # __file__ is installer.pyz/__main__.py inside the zipapp.
    parser = argparse.ArgumentParser(description=__doc__)
    if not offline:
        parser.add_argument('--from-build', action='store_true', help='copy this checkout’s built //:gate without downloading')
    parser.add_argument('--replace-preview', action='store_true', help='switch a previous preview symlink; keep its files')
    args = parser.parse_args()
    if sys.version_info < (3, 10) or sys.platform != 'linux' or platform.machine() != 'x86_64':
        raise ValueError('Use Linux x86-64 with glibc and Python 3.10 or newer.')
    os.umask(0o077)
    prefix = Path.home().resolve() / '.local'
    link = prefix / 'bin/openrattle'
    builds = prefix / 'opt/openrattle-versions'
    old = link.readlink() if link.is_symlink() else None
    managed = old and old.name == 'openrattle' and old.parent.parent == builds and old.parent.name.startswith('build-')
    legacy = old in (prefix / 'opt/openrattle/openrattle', prefix / 'opt/openrattle-preview/src/openrattle')
    if os.path.lexists(link) and not (managed or (args.replace_preview and legacy)):
        hint = ' Rerun with --replace-preview to switch from the previous preview.' if legacy else ''
        raise ValueError(f'Keeping existing launcher at {link}.{hint}')
    link.parent.mkdir(parents=True, exist_ok=True)
    builds.mkdir(parents=True, exist_ok=True)
    if builds.is_symlink() or builds.stat().st_uid != os.getuid() or builds.stat().st_mode & 0o077:
        raise ValueError(f'Expected a private directory (0700): {builds}')
    with tempfile.TemporaryDirectory(dir=builds) as tmp:
        stage = Path(tmp) / 'app'
        stage.mkdir()
        if offline:
            print('Unpacking the offline Linux bundle…', flush=True)
            unpack(ROOT, stage)
        else:
            source_install(stage, args.from_build)
        print('Checking files and running the offline demo…', flush=True)
        check_files(stage)
        destination = builds / ('build-' + digest(stage / 'SHA256SUMS')[:16])
        if os.path.lexists(destination):
            if destination.is_symlink() or not destination.is_dir():
                raise ValueError('Unexpected installation directory.')
            if (destination / 'SHA256SUMS').read_bytes() != (stage / 'SHA256SUMS').read_bytes():
                raise ValueError('Existing installation manifest changed. Choose a clean installation first.')
            check_files(destination)
        else:
            stage.rename(destination)
        target = destination / 'openrattle'
        if old is None:
            link.symlink_to(target)
        elif old != target:
            if link.readlink() != old:
                raise ValueError('Launcher changed during installation; left it untouched.')
            new = Path(tmp) / 'launcher'
            new.symlink_to(target)
            os.replace(new, link)
            print(f'Previous version kept at {old.parent}')
    print(f'Installed {link}')
    if str(link.parent) not in os.get_exec_path():
        print('For this shell: export PATH="$HOME/.local/bin:$PATH"')
    print('Try: openrattle --tour   ·   Check setup: openrattle --doctor')


if __name__ == '__main__':
    try:
        install()
    except (OSError, ValueError, subprocess.SubprocessError, zipfile.BadZipFile, tarfile.TarError) as exc:
        sys.exit(f'Install stopped: {exc}')
    except KeyboardInterrupt:
        sys.exit('Install interrupted.')
