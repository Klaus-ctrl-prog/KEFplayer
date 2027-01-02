"""Build and verify the portable Windows ZIP from a checkout and pinned local wheels."""

import argparse
import hashlib
import os
import re
import subprocess
import sys
import tomllib
from datetime import datetime, timezone
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EPOCH = 1797893923  # Fixed archive timestamp for reproducible builds, independent of checkout date.
PINS = HERE / "requirements-build.txt"
LICENSES = {"cffi", "pycparser", "setuptools", "packaging", "typing_extensions",
            "pyinstaller", "miniaudio"}
SKIP_METADATA = {"REQUESTED", "INSTALLER", "RECORD", "DELVEWHEEL", "WHEEL"}
EXCLUDE = {".venv", ".git", "__pycache__", "_lokale-kopien", "entwicklung", "profiles", "logs"}
PRIVATE = {".log", ".json", ".jsonl", ".ini", ".wav", ".flac", ".mdat", ".pyc", ".key", ".pem"}


def digest(file: Path) -> str:
    return hashlib.sha256(file.read_bytes()).hexdigest()


def wheels(folder: Path) -> dict[str, Path]:
    """Use only the exact files bound by the lock file, including for license texts."""
    result = {}
    for line in PINS.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        match = re.fullmatch(r"([\w-]+)==([\d.]+) --hash=sha256:([0-9a-f]{64})", line)
        if not match:
            raise ValueError(f"Invalid dependency pin {line!r}")
        name, version, sha = match.groups()
        key = name.replace("-", "_").lower()
        files = [p for p in folder.glob(f"{key}-{version}-*.whl") if digest(p) == sha]
        if len(files) != 1 or key in result:
            raise ValueError(f"Need exactly one matching wheel for {name} {version}")
        result[key] = files[0]
    if not LICENSES <= result.keys():
        raise ValueError("Missing license source")
    return result


def package(dist: Path, target: Path, packages: dict[str, Path]) -> Path:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    version = project["project"]["version"]
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Unexpected version")
    assets: dict[str, Path | bytes] = {}
    for file in dist.rglob("*"):
        if file.is_dir():
            continue
        rel = file.relative_to(dist)
        if file.resolve() != file or (
            rel.as_posix() != "RoomEQ Player.exe" and rel.parts[0] != "_internal"
        ):
            raise ValueError(f"Unexpected build path {rel}")
        blocked = EXCLUDE.intersection(part.lower() for part in rel.parts)
        if blocked or file.suffix.lower() in PRIVATE:
            raise ValueError(f"Unexpected build data {rel}")
        if file.name in SKIP_METADATA and file.parent.name.endswith(".dist-info"):
            continue
        assets[rel.as_posix()] = file
    required = {"RoomEQ Player.exe", "_internal/python312.dll", "_internal/_tkinter.pyd",
                "_internal/tk86t.dll", "_internal/_miniaudio.pyd",
                 "_internal/_soundfile_data/libsndfile_x64.dll"}
    if required - assets.keys():
        raise ValueError(f"Missing runtime files {required - assets.keys()}")
    readme = (HERE / "LIESMICH.txt").read_text(encoding="utf-8")
    if not readme.startswith(f"RoomEQ-Player {version} "):
        raise ValueError("LIESMICH version differs")
    assets["LIESMICH.txt"] = readme.replace("\n", "\r\n").encode("utf-8-sig")
    license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assets["_internal/Lizenzen/RoomEQ Player.txt"] = license_text.replace("\n", "\r\n").encode()
    assets["_internal/Lizenzen/Python.txt"] = Path(sys.base_prefix) / "LICENSE.txt"
    for name in sorted(LICENSES):
        with ZipFile(packages[name]) as wheel:
            docs = [f for f in wheel.namelist() if re.search(
                r"\.dist-info/(?:licenses/)?(?:LICENSE|COPYING|NOTICE)", f, re.I)]
            if not docs:
                raise ValueError(f"License not found for {name}")
            for i, doc in enumerate(docs, 1):
                assets[f"_internal/Lizenzen/{name}-{i}.txt"] = wheel.read(doc)
    if len(assets) != len({k.casefold() for k in assets}):
        raise ValueError("Ambiguous archive names")
    when = datetime.fromtimestamp(EPOCH, timezone.utc).timetuple()[:6]
    target.mkdir()
    path = target / f"RoomEQ-Player-{version}-windows-portable.zip"
    with ZipFile(path, "x") as archive:
        for name, value in sorted(assets.items()):
            entry = ZipInfo("RoomEQ Player/" + name, when)
            entry.create_system = 0
            entry.external_attr = 0x20
            data = value if isinstance(value, bytes) else value.read_bytes()
            archive.writestr(entry, data, compress_type=ZIP_DEFLATED, compresslevel=6)
    with ZipFile(path) as archive:
        if archive.testzip() is not None:
            raise ValueError("ZIP integrity check failed")
    checksum = f"{digest(path)}  {path.name}\n"
    path.with_suffix(".zip.sha256").write_text(checksum, encoding="ascii")
    print(checksum.strip())
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheels", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if sys.platform != "win32" or sys.version_info[:2] != (3, 12) or sys.maxsize < 2**32:
        parser.error("Use 64-bit CPython 3.12 on Windows")
    folder, out = args.wheels.resolve(), args.out.resolve()
    if out.is_relative_to(ROOT) or out.exists():
        parser.error("Choose a new build directory outside the repository")
    packages = wheels(folder)
    out.mkdir(parents=True)
    venv = out / "umgebung"
    python = venv / "Scripts/python.exe"
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("PYTHON", "PYI_"))}
    env.update(PYTHONHASHSEED="0", SOURCE_DATE_EPOCH=str(EPOCH), PYTHONDONTWRITEBYTECODE="1",
               PYINSTALLER_CONFIG_DIR=str(out / "pyinstaller-cache"))

    def run(*args: str | Path) -> None:
        subprocess.run(list(args), cwd=ROOT, check=True, env=env)

    run(sys.executable, "-I", "-m", "venv", "--without-pip", venv)
    pip = [sys.executable, "-I", "-B", "-m", "pip", "--isolated", "--disable-pip-version-check",
           "--python", str(python)]
    run(*pip, "install", "--no-index", "--no-compile", "--no-deps", "--no-cache-dir",
        "--only-binary=:all:", "--require-hashes", "--find-links", folder, "-r", PINS)
    run(*pip, "check")
    env["PATH"] = os.pathsep.join([
        str(python.parent), sys.base_prefix, str(Path(env["WINDIR"]) / "System32"), env["WINDIR"],
    ])
    run(python, "-B", "-m", "PyInstaller", "--distpath", out / "dist", "--workpath",
        out / "obj", HERE / "kefplayer.spec")
    package(out / "dist/RoomEQ Player", out / "Paket", packages)


if __name__ == "__main__":
    main()
