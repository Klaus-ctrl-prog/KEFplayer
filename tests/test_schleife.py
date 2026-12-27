import json
from pathlib import Path
import tempfile
import threading
import time
import unittest

from kefplayer.gui import schleife as loop


class Schleife(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name).resolve()
        self.stop = threading.Event()
        self.meldungen = []

    def lauf(self, arbeit, **opts):
        return loop.lauf(
            self.out, "test", arbeit, self.stop, lambda *m: self.meldungen.append(m), **opts
        )

    def test_eine_stunde_simuliert(self):
        sim = [0.0]

        def warten(sekunden):
            sim[0] += sekunden

        def offen(_):
            raise loop.Warten("offen")

        start = time.process_time()
        self.assertEqual("ende", self.lauf(offen, uhr=lambda: sim[0], warte=warten))
        cpu = time.process_time() - start
        records = next(self.out.glob("*.jsonl")).read_text("utf8").splitlines()
        self.assertEqual(len(records), 360)
        self.assertEqual(json.loads(records[-1])["nr"], 360)
        self.assertEqual(len(self.meldungen), 2)
        print(f"Idle 360 checks / 1 h simulated, CPU {cpu:.5f} s")

    def test_gleicher_fehler_zweimal(self):
        def aus(_):
            raise ValueError("Unklar")

        self.assertEqual("abbruch", self.lauf(aus, warte=lambda _: False))
        self.assertEqual([x[0] for x in self.meldungen], ["fehler", "abbruch"])

    def test_stoppen_waehrend_schritt(self):
        def arbeit(stopp):
            stopp.set()
            loop.aktiv(stopp)

        self.assertEqual("stopp", self.lauf(arbeit))

    def test_konkurrenz_und_absturz(self):
        with self.assertRaises(InterruptedError):
            with loop.exklusiv(self.out, "test"):
                with self.assertRaises(RuntimeError):
                    self.lauf(lambda _: "ok", anzahl=1)
                raise InterruptedError()
        self.assertEqual("ende", self.lauf(lambda _: "ok", anzahl=1))
