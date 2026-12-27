"""Puts the program in a single file, sugguf.pyz, that needs nothing installed and works the same on Windows and Linux.

  python build.py           creates or updates it
  python build.py --check   only says whether it is up to date (0) or not (1)

It carries the libraries exactly as published on PyPI. They are downloaded once to third_party/, and must match the hashes
in SHA256SUMS. Their compiled parts are left out: they are optional, and only work on one system."""
from __future__ import annotations

import hashlib
import io
from pathlib import Path
import re
import subprocess
import sys
import zipfile

HERE = Path(__file__).resolve().parent
# Read, not imported: the tests must load the program from the file that this makes.
NAME = re.search(r'^NAME = "(\w+)"', (HERE / "model_reviewer/__init__.py").read_text("utf-8"), re.MULTILINE)[1]
TARGET = HERE / (NAME.lower() + ".pyz")


def libraries() -> dict[str, str]:
    """The file of each library, with its hash. Those that are not here yet are downloaded."""
    folder = HERE / "third_party"
    files = dict(reversed(line.split()) for line in (folder / "SHA256SUMS").read_text("utf-8").splitlines())
    if missing := ["==".join(name.split("-")[:2]) for name in files if not (folder / name).is_file()]:
        subprocess.run([sys.executable, "-m", "pip", "download", "--quiet", "--no-deps", "--only-binary", ":all:", "--platform", "win_amd64",
                        "--python-version", "3.12", "--dest", str(folder), *missing], check=True)
    return files


def contents() -> dict[str, bytes]:
    files = {"__main__.py": (HERE / (NAME.lower() + ".py")).read_bytes(), "LICENSE": (HERE / "LICENSE").read_bytes()}
    for folder in ("model_reviewer", "official-templates", "official-vocabularies"):
        files.update({path.relative_to(HERE).as_posix(): path.read_bytes() for path in (HERE / folder).rglob("*")
                      if path.is_file() and "__pycache__" not in path.parts})
    for name, expected in libraries().items():
        data = (HERE / "third_party" / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            raise SystemExit(f"{name} is not the published one: its hash does not match")
        with zipfile.ZipFile(io.BytesIO(data)) as wheel:
            files.update({row: wheel.read(row) for row in wheel.namelist() if not row.endswith(("/", ".pyd", ".so", ".c", ".pyi"))})
    return dict(sorted(files.items()))


def is_current() -> bool:
    if not TARGET.is_file():
        return False
    with zipfile.ZipFile(TARGET) as pack:
        return {name: pack.read(name) for name in pack.namelist()} == contents()


def build() -> bytes:
    """Always the same file for the same content: without the date or the computer it is made on."""
    data = io.BytesIO(b"#!/usr/bin/env python3\n")
    data.seek(0, io.SEEK_END)
    with zipfile.ZipFile(data, "a", zipfile.ZIP_DEFLATED) as pack:
        for name, content in contents().items():
            row = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            row.compress_type, row.create_system, row.external_attr = zipfile.ZIP_DEFLATED, 3, 0o644 << 16
            pack.writestr(row, content)
    return data.getvalue()


if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]:
        sys.exit(0 if is_current() else 1)
    TARGET.write_bytes(build())
    print(f"{TARGET}: {TARGET.stat().st_size // 1024} KB, {len(contents())} files")
