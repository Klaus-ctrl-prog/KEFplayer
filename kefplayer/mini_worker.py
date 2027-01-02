"""Private stdin → stdout worker for an already checked MP3 or FLAC connection.

No filename, URL, device API or recovery loop. A decoder failure ends only this
process. The receiver owns format validation, cancellation and reconnection.
"""
from __future__ import annotations

import re
import sys
from typing import BinaryIO, Iterator


def _header(source: BinaryIO, codec: str, rate: int) -> bytes:
    if codec == "mp3":
        h = source.read(4)
        if (len(h) != 4 or h[0] != 255 or h[1] & 254 != 250
                or (44100, 48000, 32000, 0)[(h[2] >> 2) & 3] != rate):
            raise ValueError("MP3")
        return h
    if codec != "flac":
        raise ValueError("codec")
    h = source.read(42)
    if (len(h) != 42 or h[:4] != b"fLaC" or h[4] & 127 or h[5:8] != b"\x00\x00\x22"
            or int.from_bytes(h[18:21], "big") >> 4 != rate):
        raise ValueError("FLAC")
    # Discard optional metadata rather than seeking on an unbounded pipe.
    remaining = 1024 * 1024
    end = bool(h[4] & 128)
    while not end:
        block = source.read(4)
        if len(block) != 4 or block[0] & 127 in (0, 127):
            raise ValueError("metadata")
        size = int.from_bytes(block[1:], "big")
        remaining -= size + 4
        if remaining < 0 or len(source.read(size)) != size:
            raise ValueError("metadata")
        end = bool(block[0] & 128)
    return h[:4] + b"\x80" + h[5:]


def _crc_value(value: int) -> int:
    # FLAC frame CRC-16 (polynomial 0x8005, non-reflected).
    value <<= 8
    for _ in range(8):
        value = (value << 1) ^ (0x8005 if value & 0x8000 else 0)
    return value & 65535


_CRC = tuple(map(_crc_value, range(256)))
_BOUNDARY = re.compile(rb"\xff[\xf8\xf9]|fLaC[\x00\x80]\x00\x00\x22")
_RATES = (0, 88200, 176400, 192000, 8000, 16000, 22050, 24000, 32000, 44100, 48000, 96000)


def _frame_header(data: bytes | bytearray, pos: int) -> int:
    """Offset just beyond a complete, CRC-8 checked header, or zero."""
    if pos + 6 > len(data) or data[pos:pos + 2] not in (b"\xff\xf8", b"\xff\xf9"):
        return 0
    block, hz = divmod(data[pos + 2], 16)
    if (not block or hz == 15 or data[pos + 3] & 1 or data[pos + 3] >> 4 > 10
            or (data[pos + 3] >> 1) & 7 == 3):
        return 0
    length = 8 - (data[pos + 4] ^ 255).bit_length()
    if length in (1, 8) or (length == 7 and data[pos + 1] == 0xf8):
        return 0
    number_end = pos + 4 + max(1, length)
    end = number_end + (block - 5 if block in (6, 7) else 0)
    end += (1 if hz == 12 else 2 if hz > 12 else 0) + 1
    if end > len(data) or any(v & 0xc0 != 0x80 for v in data[pos + 5:number_end]):
        return 0
    crc = 0
    for value in data[pos:end]:
        crc ^= value
        for _ in range(8):
            crc = ((crc << 1) & 255) ^ (7 if crc & 128 else 0)
    return end if crc == 0 else 0


def _check_format(frame: bytes, rate: int, channels: int, bits: int) -> None:
    head_end = _frame_header(frame, 0)
    if not head_end or head_end + 3 > len(frame):
        raise ValueError("frame")
    hz = frame[2] & 15
    assignment = frame[3] >> 4
    width = (bits, 8, 12, -1, 16, 20, 24, 32)[(frame[3] >> 1) & 7]
    if width != bits or (assignment + 1 if assignment <= 7 else 2) != channels:
        raise ValueError("format")
    if hz < 12:
        actual = _RATES[hz] or rate
    else:
        # Explicit rate immediately precedes the header checksum.
        end = head_end - 1
        pos = end - (1 if hz == 12 else 2)
        actual = int.from_bytes(frame[pos:end], "big") * (1000, 1, 10)[hz - 12]
    if actual != rate:
        raise ValueError("rate change")


def _flac_frames(source: BinaryIO, prefix: bytes, rate: int) -> Iterator[bytes]:
    """Wait for a complete frame, including on streams with no sample count.

    A sync word can occur in the payload even after a zero frame CRC.
    Wait for up to 16 header bytes (4 + 7 + 2 + 2 + 1) across reads.
    Check the next header independently of rate so a real switch is caught.
    """
    channels = ((prefix[20] >> 1) & 7) + 1
    bits = ((prefix[20] & 1) << 4 | (prefix[21] >> 4)) + 1
    buf = bytearray()
    start = pos = crc = 0
    while True:
        chunk = source.read(8192)
        buf.extend(chunk)
        end = max(0, len(buf) - 15) if chunk else len(buf)
        while pos < end:
            match = _BOUNDARY.search(buf, max(pos, start + 2))
            limit = min(end, match.start()) if match else end
            for value in buf[pos:limit]:
                crc = ((crc << 8) & 65535) ^ _CRC[(crc >> 8) ^ value]
            pos = limit
            if pos == end and chunk:
                break
            if crc == 0 and (pos == len(buf) or buf[pos:pos + 4] == b"fLaC"
                             or _frame_header(buf, pos)):
                frame = bytes(buf[start:pos])
                _check_format(frame, rate, channels, bits)
                yield frame
                start = pos
                if buf[pos:pos + 4] == b"fLaC":
                    raise ValueError("second FLAC stream")
            elif pos < end:
                crc = ((crc << 8) & 65535) ^ _CRC[(crc >> 8) ^ buf[pos]]
                pos += 1
        if start:
            del buf[:start]
            pos -= start
            start = 0
        if not chunk:
            if buf:
                raise ValueError("incomplete FLAC frame")
            return
        if len(buf) > 3 * 1024 * 1024:
            raise ValueError("frame size")


def decode(source: BinaryIO, dest: BinaryIO, codec: str, rate: int) -> None:
    if sys.byteorder != "little" or rate not in (32000, 44100, 48000, 88200, 96000, 176400, 192000):
        raise ValueError("rate")
    prefix = _header(source, codec, rate)
    import miniaudio as ma

    class Pipe(ma.StreamableSource):
        def __init__(self):
            self.pending = prefix
            self.frames = _flac_frames(source, prefix, rate)

        def read(self, num_bytes: int) -> bytes:
            if not 0 < num_bytes <= 1024 * 1024:
                raise ValueError("size")
            data = bytearray()
            while len(data) < num_bytes:
                if not self.pending:
                    if codec == "mp3":
                        data.extend(source.read(num_bytes - len(data)))
                        break
                    self.pending = memoryview(next(self.frames, b""))
                    if not self.pending:
                        break
                n = num_bytes - len(data)
                data.extend(self.pending[:n])
                self.pending = self.pending[n:]
            return bytes(data)

    pipe = Pipe()
    encoding = ma.FileFormat.MP3 if codec == "mp3" else ma.FileFormat.FLAC
    # Zero requests the native input rate. Only sample representation and
    # channel count may change. No second resampler behind the profile.
    frames = 0
    with pipe:
        for samples in ma.stream_any(
            pipe, encoding, ma.SampleFormat.FLOAT32, nchannels=2,
            sample_rate=0, frames_to_read=1024,
        ):
            if pipe.error_in_readcallback or len(samples) % 2 or samples.itemsize != 4:
                raise ValueError("PCM")
            dest.write(samples.tobytes())
            frames += len(samples) // 2
        dest.flush()
    if not frames or pipe.error_in_readcallback:
        raise ValueError("empty")
    if codec == "flac":
        declared = int.from_bytes(prefix[21:26], "big") & ((1 << 36) - 1)
        if declared and frames != declared:
            raise ValueError("incomplete")


def main(args: list[str]) -> int:
    if len(args) != 2:
        return 2
    try:
        decode(sys.stdin.buffer, sys.stdout.buffer, args[0], int(args[1]))
    except Exception:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
