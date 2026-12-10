#!/usr/bin/env python3
"""Verify the legacy redirect map two ways, and write what was measured.

1. STATIC — every row of tools/legacy-301-map.json has a file on disk whose canonical, meta refresh and
   location.replace all name the row's target, with noindex and no relative forward.
2. LIVE — every target answers HTTP 200 on the wire (a map that points at 404s is worse than no map).

  python3 tools/verify-legacy-map.py            # human table + writes tools/legacy-301-map.verified.json
  python3 tools/verify-legacy-map.py --quiet    # exit code only
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAP = os.path.join(ROOT, "tools", "legacy-301-map.json")
OUT = os.path.join(ROOT, "tools", "legacy-301-map.verified.json")

CANON = re.compile(r'<link rel="canonical" href="([^"]+)"')
REFRESH = re.compile(r'<meta http-equiv="refresh" content="0; url=([^"]+)"')
REPLACE = re.compile(r'location\.replace\("([^"]+)"')
ROBOTS = re.compile(r'<meta name="robots" content="([^"]+)"')


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


OP = urllib.request.build_opener(NoRedirect)


def probe(url: str) -> int | str:
    req = urllib.request.Request(url, headers={"User-Agent": "ol-legacy-map/1.0",
                                               "Cache-Control": "no-cache"})
    try:
        with OP.open(req, timeout=25) as r:
            r.read(128)
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception as e:
        return f"{type(e).__name__}"


def file_for(legacy: str) -> str:
    if legacy in ("/", ""):
        return "index.html"
    if legacy.endswith("/"):
        return legacy.strip("/") + "/index.html"
    return legacy.lstrip("/")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--no-live", action="store_true")
    a = ap.parse_args()
    doc = json.load(open(MAP, encoding="utf-8"))

    rows, fails = [], []
    for r in doc["rows"]:
        legacy, target = r["legacy"], r["target"]
        rel = file_for(legacy)
        path = os.path.join(ROOT, rel)
        problems = []
        if not os.path.exists(path):
            problems.append("missing file " + rel)
            text = ""
        else:
            text = open(path, encoding="utf-8").read()
        c, rf, js, rb = CANON.search(text), REFRESH.search(text), REPLACE.search(text), ROBOTS.search(text)
        if not c or c.group(1) != target:
            problems.append("canonical %s != %s" % (c.group(1) if c else None, target))
        if not rf or rf.group(1) != target:
            problems.append("refresh %s != %s" % (rf.group(1) if rf else None, target))
        if not js or js.group(1) != target:
            problems.append("js forward %s != %s" % (js.group(1) if js else None, target))
        if not rb or "noindex" not in rb.group(1):
            problems.append("robots %s lacks noindex" % (rb.group(1) if rb else None))
        if rel != "index.html" and legacy.endswith("/") is False and legacy.count("/") > 1:
            pass
        live = None if a.no_live else probe(target)
        if live is not None and live != 200:
            problems.append("target http=%s" % live)
        rows.append({"legacy_path": legacy, "file": rel, "target": target,
                     "target_http": live, "ok": not problems, "problems": problems})
        if problems:
            fails.append(rows[-1])
        if not a.quiet:
            print(f"{'ok ' if not problems else 'FAIL'} {legacy:<42} -> {live} {target}"
                  + ("" if not problems else "  " + "; ".join(problems)))

    for rel in doc.get("remove", []):
        if os.path.exists(os.path.join(ROOT, rel)):
            fails.append({"file": rel, "problems": ["should have been removed from the published root"]})
            if not a.quiet:
                print(f"FAIL {rel} still present")

    summary = {"rows": len(rows), "failures": len(fails),
               "targets_200": sum(1 for r in rows if r["target_http"] == 200),
               "live_probed": not a.no_live}
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump({"summary": summary, "rows": rows, "failures": fails}, fh, indent=1)
    if not a.quiet:
        print(json.dumps(summary))
        if fails:
            print("FAILURES:\n" + json.dumps(fails, indent=1)[:3000])
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
