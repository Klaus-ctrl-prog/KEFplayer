"""Test only the extracted Windows binary and a loopback-only renderer."""
import argparse
import io
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
import soundfile as sf

BASE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BASE / "tests"))
sys.path.insert(0, str(BASE))
from mock_renderer import MockRenderer  # noqa: E402


def verify(exe: Path | None) -> None:
    with tempfile.TemporaryDirectory(prefix="RoomEQ Test ") as folder:
        def run(*args: str) -> str:
            module = "kefplayer.gui" if "--selftest" in args else "kefplayer"
            command = [str(exe)] if exe else [sys.executable, "-B", "-m", module]
            result = subprocess.run(
                [*command, *args], cwd=folder if exe else BASE, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60,
                check=True,
            )
            return result.stdout.decode("utf-8", errors="replace")

        version = "RoomEQ-Player 0.8.0" if exe else "kefplayer 0.8.0"
        if exe:
            # Exercise the real bundled dependency and binary stdio without
            # playback, a radio connection or access to the source package.
            pcm = np.zeros((12001, 2), dtype=np.float32)
            pcm[501, 0], pcm[900, 1] = .125, -.25
            buf = io.BytesIO()
            sf.write(buf, pcm, 44100, format="FLAC", subtype="PCM_24")
            result = subprocess.run(
                [str(exe), "--roomeq-decode", "flac", "44100"],
                cwd=folder, input=buf.getvalue(), capture_output=True, timeout=30, check=True,
            )
            if result.stdout != pcm.astype("<f4").tobytes():
                raise ValueError("Portable FLAC decoding failed")
        if run("--version").strip() != version:
            raise RuntimeError("Unexpected version")
        if "RoomEQ-Player" not in run("--help"):
            raise RuntimeError("CLI check failed")
        track = Path(folder) / "silence.flac"
        sf.write(track, np.zeros((96000, 2)), 48000)
        probe = run("--selftest", "--queue", str(track))
        if any(s not in probe for s in ("Tk ", "Radio DSP OK", "FLAC queue OK, no playback")):
            raise RuntimeError("Window, queue or radio simulation failed")
        print("Hidden window, FLAC queue without playback and simulated radio passed.")
        with MockRenderer(ssdp=False, speedup=1.0) as sim:
            run("play", str(track), "--renderer", sim.location,
                "--bind", "127.0.0.1", "--host-ip", "127.0.0.1",
                "--port", "0", "--no-api", "--no-health", "--log", str(track.with_suffix(".log")))
            if len(sim.fetched) != 1 or sim.fetched[0]["data"] != track.read_bytes():
                raise RuntimeError("Expected one unchanged FLAC file")
            if [entry[0] for entry in sim.timeline] != ["start", "end"]:
                raise RuntimeError("Playback incomplete")
        print("Version, help, window and loopback playback passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--exe", type=Path)
    mode.add_argument("--source", action="store_true")
    args = parser.parse_args()
    verify(None if args.source else args.exe.resolve(strict=True))
