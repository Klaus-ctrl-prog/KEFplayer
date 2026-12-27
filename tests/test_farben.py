"""Check contrast on the actual drawing surfaces and ensure a non-colour cue."""
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kefplayer.gui import farben as f  # noqa: E402


def luminance(color: str) -> float:
    def linear(x: float) -> float:
        return x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4
    return sum(w * linear(int(color[i:i+2], 16) / 255)
               for i, w in zip((1, 3, 5), (.2126, .7152, .0722), strict=True))


class Contrast(unittest.TestCase):
    def test_contrast(self) -> None:
        for p in (f.DARK, f.LIGHT, f.PAPER):
            for a, b in (("base", "text"), ("field", "text"), ("button", "text"),
                         ("main", "ink"), ("stop", "bright"), ("field", "muted"),
                         ("base", "muted"), ("base", "focus"), ("field", "focus"),
                         *(("base", key) for key in f.LINES),
                         *(("field", key) for key in f.LINES)):
                x, y = sorted((luminance(p[a]), luminance(p[b])))
                self.assertGreaterEqual((y + .05) / (x + .05), 4.5, (a, b, p[a], p[b]))

    def test_curves(self) -> None:
        self.assertEqual(len(set(f.LINES.values())), 4)
        self.assertEqual(f.PAPER["base"], "#ffffff")
