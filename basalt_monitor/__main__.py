"""Entry point: python -m basalt_monitor [--url] [--key-file] [--probe].

--probe fetches one snapshot and prints a summary — the headless check the
TUIs' --once plays for the GUI.
"""
from __future__ import annotations

import argparse
import sys

from .config import DEF_KEY_FILE, DEF_URL


def read_key(path: str) -> str:
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    except OSError as e:
        sys.exit(f"basalt-monitor: cannot read key file {path}: {e}")


def probe(base: str, key: str) -> int:
    from .client import BasaltClient, BasaltError
    try:
        st, sl, m = BasaltClient(base, key).collect()
    except BasaltError as e:
        sys.exit(f"basalt-monitor: engine is not running at {base}: {e}")
    em = m.get("experts_map") or {}
    tier = em.get("tier") or []
    routed = em.get("routed") or []
    print(f"status : model={st.get('model')} engine={st.get('engine')} "
          f"loaded={st.get('loaded')} uptime={st.get('uptime_s')}s")
    print(f"slots  : {len(sl)} slot(s), states={[s.get('state') for s in sl]}")
    lv = m.get("live") or {}
    print(f"live   : state={lv.get('state')} queued={lv.get('queued')} kv={lv.get('kv')}")
    print(f"map    : {len(tier)} cells, total={em.get('total')}, "
          f"window={em.get('window_s')}s, routed_nonzero={sum(1 for v in routed if v)}")
    print(f"requests: {len(m.get('requests') or [])} recent")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="basalt-monitor",
                                 description="GTK4 desktop monitor for the Basalt engine.")
    ap.add_argument("--url", default=DEF_URL, help=f"server base url (default {DEF_URL})")
    ap.add_argument("--key-file", default=DEF_KEY_FILE,
                    help=f"api key file (default {DEF_KEY_FILE})")
    ap.add_argument("--probe", action="store_true",
                    help="fetch one snapshot, print a summary and exit")
    a = ap.parse_args(argv)
    if a.probe:
        return probe(a.url, read_key(a.key_file))
    from .window import run_app
    return run_app(a.url, read_key(a.key_file))


if __name__ == "__main__":
    raise SystemExit(main())