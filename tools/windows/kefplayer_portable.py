"""Windows-Einstieg für das portable Paket mit GUI und Kommandozeile."""

import multiprocessing
import sys


def main(args: list[str]) -> int:
    if args[:1] == ["--roomeq-decode"]:
        from kefplayer.mini_worker import main as decode

        return decode(args[1:])

    if not args or args[0] in {"gui", "--selftest", "--no-dpi", "--queue"}:
        from kefplayer.gui.__main__ import main as gui_main

        return gui_main(args[1:] if args[:1] == ["gui"] else args)

    from kefplayer.cli import main as cli_main

    return cli_main(args)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main(sys.argv[1:]))
