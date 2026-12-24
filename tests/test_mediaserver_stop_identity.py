import threading
import urllib.error
import urllib.request

from kefplayer.mediaserver import MediaServer


def _reachable(port: int) -> bool:
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{port}/nicht-vorhanden", timeout=2)
    except urllib.error.HTTPError:
        return True  # Server antwortet (404)
    except OSError:
        return False
    return True


def test_late_stop_does_not_clear_newly_started_server():
    """Ein verspaeteter Stop des alten Servers darf den inzwischen neu gestarteten nicht
    austragen.
    """
    s = MediaServer(bind="127.0.0.1", port=0)
    s.start()
    old = s._httpd
    gate, entered = threading.Event(), threading.Event()
    real_shutdown = old.shutdown

    def slow_shutdown():
        entered.set()
        gate.wait(5)
        real_shutdown()

    old.shutdown = slow_shutdown
    t = threading.Thread(target=s.stop, daemon=True)
    t.start()
    assert entered.wait(5)
    s.start()  # Neustart, waehrend der alte Stop noch haengt
    new = s._httpd
    assert new is not old
    gate.set()
    t.join(5)
    assert not t.is_alive()
    try:
        assert s._httpd is new
        assert _reachable(s.port)
    finally:
        s.stop()
    assert s._httpd is None


def test_normal_stop_clears_server():
    s = MediaServer(bind="127.0.0.1", port=0)
    s.start()
    s.stop()
    assert s._httpd is None
    s.stop()  # zweiter Stop ist harmlos
