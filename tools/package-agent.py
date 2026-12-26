#!/usr/bin/env python3
"""Package the built Linux agent and checker as an offline installer or tarball."""
import argparse
import hashlib
import os
import shutil
import subprocess
import tarfile
import tempfile
import zipapp
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = ROOT.parent / "rattle-fork"


def copy(src, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, target)  # Dereference upstream's source symlinks.


def notices(source, out):
    for path in source.rglob("*"):
        if path.name.upper().startswith(("COPYRIGHT", "NOTICE", "LICEN", "COPYING")) and path.is_file():
            copy(path, out / path.relative_to(source))


def stage(folder):
    for name in ("LICENSE", "openrattle", "docs/WORKSPACE.md", "benchmark/__init__.py", "benchmark/replay.py",
                 "benchmark/replay_checks.py", "benchmark/proof/Lib.antt", "benchmark/proof/antt-project.json"):
        copy(ROOT / name, folder / name)
    (folder / "openrattle").chmod(0o755)
    for file in (ROOT / "openrattle_cli").glob("*.py"):
        copy(file, folder / file.relative_to(ROOT))
    for src, name in [(ROOT / "bazel-bin/gate", "gate"),
                      (UPSTREAM / "antt/target/release/antt", "antt/bin/antt")]:
        target = folder / "runtime" / name
        copy(src, target)
        target.chmod(0o755)
    lib = UPSTREAM / "antt/lib"
    for path in lib.rglob("*"):
        if path.is_file() and path.suffix in (".json", ".antt"):
            copy(path, folder / "runtime/antt/lib" / path.relative_to(lib))
    licenses = folder / "notices"
    for path in ("NOTICE", "LICENSE", "rattle/NOTICE", "antt/NOTICE.md"):
        copy(UPSTREAM / path, licenses / path)
    copy(ROOT.parent / "rattle-json/LICENSE", licenses / "rattle-json/LICENSE")
    for path in ("rattle/library", "antt/third_party"):
        notices(UPSTREAM / path, licenses / path)
    cargo = Path(os.environ.get("CARGO_HOME", Path.home() / ".cargo")) / "registry/src"
    for dep in ("mimalloc", "libmimalloc-sys", "zmij"):
        crates = list(cargo.glob(f"*/{dep}-[0-9]*"))
        if not crates:
            raise RuntimeError(f"missing Cargo sources for {dep} notices")
        for crate in crates:
            notices(crate, licenses / "cargo" / crate.name)
    # Smoke-test the actual staged layout with no developer environment.
    subprocess.run([folder / "openrattle", "--demo"], env={"PATH": "/usr/bin:/bin"},
                   cwd="/", check=True, timeout=150)
    sums = [f"{hashlib.sha256(file.read_bytes()).hexdigest()}  {file.relative_to(folder)}\n"
            for file in sorted(folder.rglob("*")) if file.is_file()]
    (folder / "SHA256SUMS").write_text("".join(sums))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="new .pyz installer or .tar.gz archive")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "openrattle-linux-x86_64"
        stage(folder)
        if args.archive.suffix == '.pyz':
            copy(ROOT / 'install.py', folder / '__main__.py')
            with args.archive.open('xb') as out:
                zipapp.create_archive(folder, out, compressed=True, interpreter='/usr/bin/env -S python3 -IB')
            args.archive.chmod(0o755)
        else:
            with tarfile.open(args.archive, "x:gz") as archive:
                archive.add(folder, arcname=folder.name)
    print(hashlib.sha256(args.archive.read_bytes()).hexdigest(), args.archive)


if __name__ == "__main__":
    main()
