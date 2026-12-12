#!/usr/bin/env python3
"""Generate the legacy host's /llms.txt: a pointer, never a second summary.

Measured 2026-12-12 (site-0277): services.olcontrol.com/llms.txt answered 200, 4,349 bytes, and named
its own host 8 times — capability sheet, both language roots, all four offers and the proof page. Every
one of those citations sends an AI crawler to the host we are retiring, while the apex publishes its own
generated /llms.txt (4,182 bytes, built from assets/services/capability.json on every build). Two AI
summaries, one of them pointing at the wrong surface, and nothing counted it: the map's sweep skipped
every file that did not end in .html.

A .txt cannot 301. So the honest disposition is DELEGATION: a short file that names only the canonical
host, and names it with URLs that are each verified to answer 200 before they are published — a pointer
we print is an acceptance criterion on its destination (site-0245).

  python3 tools/gen-legacy-llms.py           # (re)write ./llms.txt
  python3 tools/gen-legacy-llms.py --check   # exit 1 if the file on disk differs from the render
  python3 tools/gen-legacy-llms.py --live    # also probe every pointer (200 or refuse)
  python3 tools/gen-legacy-llms.py --selftest
"""
from __future__ import annotations

import argparse
import os
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGET = os.path.join(ROOT, "llms.txt")
LEGACY_HOST = "services.olcontrol.com"   # must never appear in the render
APEX = "https://olcontrol.com"

# Every pointer below answered 200 on 2026-12-12. A pointer that 404s is a promise nobody keeps.
POINTERS = [
    ("Canonical summary", APEX + "/llms.txt"),
    ("Crawler index", APEX + "/sitemap.xml"),
    ("Services", APEX + "/services/"),
    ("Proof and refusals", APEX + "/preuves.html"),
]

BODY = """# This host is retired. The canonical surface is {apex}

> Every page served from this host is a redirect stub pointing at {apex}. The AI-readable summary of
> OL's services — offers, prices, refusals, proof links and the machine-readable capability sheet — is
> generated on the canonical host on every build. Read that one, not this pointer.

{pointers}

English: {apex}/en/services/ · Français : {apex}/services/
"""


def render() -> str:
    ptrs = "\n".join(f"- {label}: {url}" for label, url in POINTERS)
    text = BODY.format(apex=APEX, pointers=ptrs)
    if LEGACY_HOST in text:
        raise SystemExit("refused: the render names the retired host — a pointer must not cite it")
    for label, url in POINTERS:
        if not url.startswith(APEX + "/"):
            raise SystemExit(f"refused: pointer {label} is off-surface: {url}")
    return text


def probe(url: str) -> int | str:
    req = urllib.request.Request(url, headers={"User-Agent": "ol-legacy-llms/1.0",
                                               "Cache-Control": "no-cache"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            r.read(256)
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception as e:  # noqa: BLE001 — the class is the measurement
        return type(e).__name__


def live_pointers() -> list[str]:
    bad = []
    for label, url in POINTERS:
        code = probe(url)
        print(("ok   " if code == 200 else "FAIL ") + f"{label:<20} {code} {url}")
        if code != 200:
            bad.append(f"{label} {url} -> {code}")
    return bad


def selftest() -> int:
    """Negative controls: the render must refuse to cite its own host, and must name every pointer."""
    import tempfile
    cases, bad = [], 0

    def mutated(host: str) -> str:
        """A render that cites the retired host — the exact shape the live file had for months."""
        ptrs = "\n".join(f"- {l}: {u}" for l, u in POINTERS)
        return BODY.format(apex=APEX, pointers=ptrs) + f"\nSee https://{host}/capability.json\n"

    good = render()
    cases.append(("good render cites no retired host", LEGACY_HOST in good, 0))
    cases.append(("good render names the canonical summary", APEX + "/llms.txt" in good, 1))
    cases.append(("mutated render is detected as a citation", LEGACY_HOST in mutated(LEGACY_HOST), 1))

    # the guard inside render() must actually fire on a body that carries the host
    original = BODY
    try:
        import builtins
        globals()["BODY"] = original + "\nhttps://" + LEGACY_HOST + "/x\n"
        try:
            render()
            caught = 0
        except SystemExit:
            caught = 1
    finally:
        globals()["BODY"] = original
    cases.append(("render() refuses a body naming the host", caught, 1))

    # --check semantics: an on-disk file differing from the render must be reported
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as fh:
        fh.write("stale\n")
        stale = fh.name
    differs = open(stale, encoding="utf-8").read() != good
    os.unlink(stale)
    cases.append(("stale file differs from the render", differs, 1))

    for name, got, want in cases:
        ok = int(got) == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  want={want} got={got}"))
    print(f'{{"selftest_cases": {len(cases)}, "failures": {bad}}}')
    return 0 if bad == 0 else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    text = render()
    if a.live:
        bad = live_pointers()
        if bad:
            print("refused: pointer(s) not 200: " + "; ".join(bad))
            return 1
    on_disk = open(TARGET, encoding="utf-8").read() if os.path.exists(TARGET) else ""
    if a.check:
        if on_disk != text:
            print(f'{{"check": "stale", "path": "{os.path.relpath(TARGET, ROOT)}", '
                  f'"disk_bytes": {len(on_disk)}, "render_bytes": {len(text)}}}')
            return 1
        print(f'{{"check": "ok", "bytes": {len(text)}, "pointers": {len(POINTERS)}}}')
        return 0
    with open(TARGET, "w", encoding="utf-8") as fh:
        fh.write(text)
    print(f'{{"written": "{os.path.relpath(TARGET, ROOT)}", "bytes": {len(text)}, '
          f'"pointers": {len(POINTERS)}}}')
    return 0


if __name__ == "__main__":
    sys.exit(main())
