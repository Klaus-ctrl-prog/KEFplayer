"""Checks for the packaged program. No device, connection, or decoder executable."""
import io
from pathlib import Path
import tempfile

import numpy as np

from .. import dsp, radio_pipeline
from ..wavstream import pack_s24le
from .inbox import Inbox


def queue_check(controller, path):
    with tempfile.TemporaryDirectory() as tmp:
        receiver = Inbox(Path(tmp))
        sender = Inbox(Path(tmp))
        try:
            if not receiver.primary or sender.primary:
                raise RuntimeError("Fensterzuordnung")
            sender.send(path)
            receiver.poll(controller.add_paths, lambda msg: print(msg))
            if controller.playable() != [path] or controller.renderer is not None:
                raise RuntimeError("Warteschlange")
        finally:
            sender.close()
            receiver.close()
    print("FLAC queue OK, no playback")


def radio_check():
    x = np.zeros((4096, 2), dtype="<f4")
    x[0] = (.125, -.25)
    p = dsp.Profile(channels={0: dsp.ChannelSpec(gain_db=-3, delay_ms=1)})
    class Silence(io.BytesIO):
        def stop(self, *args):
            self.close()

    stream = radio_pipeline.RadioPipeline(Silence(x.tobytes()), p, guard_peaks=True)
    stream.start()
    try:
        src = stream.open_source()
        if src.read1()[:4] != b"RIFF":
            raise RuntimeError("WAV header")
        ref = dsp.apply_source(x, 48000, p)[0]
        expected = pack_s24le(ref[:len(x)])[0]
        buf = b""
        for _ in range(10):
            buf += src.read1(len(expected) - len(buf))
            if len(buf) == len(expected):
                break
        if buf != expected:
            raise RuntimeError("Radio DSP")
    finally:
        stream.stop()
    print("Radio DSP OK, simulated input")
