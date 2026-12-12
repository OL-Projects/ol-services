#!/usr/bin/env python3
"""Verify the legacy redirect map two ways, and write what was measured.

1. STATIC — every row of tools/legacy-301-map.json has a file on disk whose canonical, meta refresh and
   location.replace all name the row's target, with noindex and no relative forward.
2. LIVE TARGET — every target answers HTTP 200 on the wire (a map that points at 404s is worse than no map).
3. LIVE LEGACY — the legacy URL itself answers 200 *on this host* and serves the stub that names its
   target. Measured 2026-12-11: 16 of 44 rows passed (1) and (2) while the live host still answered 404
   or served old content, because the map had never been pushed. A gate that never looks at the host it
   is describing is not a gate.
4. SWEEP — no HTML file in the published root lacks a map row (an unmapped file is a URL the host still
   answers that no map can describe). 404.html is the error document and is expected.
5. FILES — the host publishes non-HTML files too, and a file cannot carry a canonical and cannot 301.
   site-0277 (2026-12-12) measured 72 of them; the sweep above skipped every one, so /llms.txt sat at 200
   for months naming its own retired host 8 times while the apex published a generated copy. Each published
   file now declares a disposition (`delegate`, `duplicate`, `unique`, `keep`, `internal`), or falls under a
   declared prefix, and the gate checks the disposition it declares.

  python3 tools/verify-legacy-map.py            # human table + writes tools/legacy-301-map.verified.json
  python3 tools/verify-legacy-map.py --quiet    # exit code only
  python3 tools/verify-legacy-map.py --no-live  # static checks + sweep only
  python3 tools/verify-legacy-map.py --legacy-host http://127.0.0.1:8123   # simulate the not-yet-pushed bytes
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAP = os.path.join(ROOT, "tools", "legacy-301-map.json")
OUT = os.path.join(ROOT, "tools", "legacy-301-map.verified.json")
LEGACY_HOST = "https://services.olcontrol.com"
HOST_NAME = LEGACY_HOST.split("://", 1)[1]
ALLOWED_UNMAPPED = {"404.html"}  # the error document, not a routable page
MAX_FILE_BYTES = 24 * 1024 * 1024  # the served dataset is 10 MB; anything larger is not a document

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


def probe_body(url: str) -> tuple[int | str, str]:
    """Status plus up to 8 KB of body — the stub itself is the evidence, not the code alone."""
    req = urllib.request.Request(url, headers={"User-Agent": "ol-legacy-map/1.0",
                                               "Cache-Control": "no-cache"})
    try:
        with OP.open(req, timeout=25) as r:
            return r.status, r.read(8192).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:
        return f"{type(e).__name__}", ""


def file_for(legacy: str) -> str:
    if legacy in ("/", ""):
        return "index.html"
    if legacy.endswith("/"):
        return legacy.strip("/") + "/index.html"
    return legacy.lstrip("/")


def legacy_of(rel: str) -> str:
    """Inverse of file_for — a published file's URL path."""
    if rel == "index.html":
        return "/"
    if rel.endswith("/index.html"):
        return "/" + rel[: -len("index.html")]
    return "/" + rel


def live_posture(body: str, target: str) -> list[str]:
    """What the LIVE bytes actually declare, parsed — not just "the target string appears somewhere".

    site-0144c (2026-12-11): the old live check was `target in body and "noindex" in body`. A stub can
    satisfy that and still tell every crawler the opposite: meta-refresh to the apex (target present),
    noindex present, and `<link rel="canonical" href="https://services.olcontrol.com/…">` naming ITSELF.
    That is precisely the defect the gate exists to prevent, and a substring test cannot see it. So the
    live body is parsed: canonical must equal the target, refresh must equal the target, robots must
    carry noindex. Unparseable means unproven, and unproven is a failure.
    """
    problems = []
    c = CANON.search(body)
    rf = REFRESH.search(body)
    rb = ROBOTS.search(body)
    if not c or c.group(1) != target:
        problems.append("live canonical %s != %s" % (c.group(1) if c else None, target))
    if not rf or rf.group(1) != target:
        problems.append("live refresh %s != %s" % (rf.group(1) if rf else None, target))
    if not rb or "noindex" not in rb.group(1):
        problems.append("live robots %s lacks noindex" % (rb.group(1) if rb else None))
    return problems


def self_citations(body: str, host: str = HOST_NAME) -> int:
    """How many times a body cites its own (retired) host as a URL."""
    return len(re.findall(r"https?://" + re.escape(host), body))


def delegate_posture(body: str, target: str, host: str = HOST_NAME) -> list[str]:
    """A published file that cannot redirect may only POINT at the canonical surface, never at itself.

    The rule the old live check lacked, applied to text: a citation of the retired host in a file a crawler
    reads on purpose (llms.txt, robots.txt) is the same defect as a self-canonical stub, and it survives
    every check that only looks at .html.
    """
    problems = []
    n = self_citations(body, host)
    if n:
        problems.append(f"cites its own retired host {n}x — a file cannot 301, so every citation here "
                        f"still resolves to the surface we are retiring")
    if target not in body:
        problems.append(f"does not name the target {target}")
    return problems


def fetch(url: str) -> tuple[int | str, bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": "ol-legacy-map/1.0",
                                               "Cache-Control": "no-cache"})
    try:
        with OP.open(req, timeout=40) as r:
            data = r.read(MAX_FILE_BYTES)
            return r.status, data
    except urllib.error.HTTPError as e:
        return e.code, b""
    except Exception as e:  # noqa: BLE001
        return f"{type(e).__name__}", b""


def selftest() -> int:
    """Negative tests for the rule above: each bad body must be REFUSED, the good one accepted."""
    T = "https://olcontrol.com/en/services/example.html"
    good = (f'<link rel="canonical" href="{T}"><meta http-equiv="refresh" content="0; url={T}">'
            '<meta name="robots" content="noindex,follow">')
    self_canon = ('<link rel="canonical" href="https://services.olcontrol.com/example/">'
                  f'<meta http-equiv="refresh" content="0; url={T}">'
                  '<meta name="robots" content="noindex,follow">')
    no_noindex = f'<link rel="canonical" href="{T}"><meta http-equiv="refresh" content="0; url={T}">'
    no_refresh = f'<link rel="canonical" href="{T}"><meta name="robots" content="noindex,follow">'
    cases = [("good stub", good, 0), ("self-canonical with apex refresh (the old substring test PASSED this)",
                                      self_canon, 1), ("no noindex", no_noindex, 1),
             ("no meta refresh", no_refresh, 1)]
    bad = 0
    results = []
    for name, body, want in cases:
        results.append((name, 1 if live_posture(body, T) else 0, want))
    A = "https://olcontrol.com/llms.txt"
    fcases = [
        ("delegating text, apex-only pointers",
         f"- Canonical summary: {A}\n- Services: https://olcontrol.com/services/\n", 0),
        ("text that names the retired host 1x",
         f"- Canonical summary: {A}\nhttps://services.olcontrol.com/capability.json\n", 1),
        ("text that names the retired host via http", f"{A}\nhttp://services.olcontrol.com/\n", 1),
        ("text that names nothing (a second summary)", "Offers: $74.99 takeoff, $290 audit.\n", 1),
    ]
    for name, body, want in fcases:
        results.append((name, 1 if delegate_posture(body, A) else 0, want))
    for name, got, want in results:
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  want={want} got={got}"))
    print(json.dumps({"selftest_cases": len(results), "failures": bad}))
    return 0 if bad == 0 else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--no-live", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--legacy-host", default=LEGACY_HOST,
                    help="override the host the legacy side is read from (local simulation of unpushed bytes)")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    legacy_host = a.legacy_host.rstrip("/")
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
        legacy_http, legacy_stub = None, None
        if not a.no_live:
            legacy_http, body = probe_body(legacy_host + legacy)
            posture = live_posture(body, target) if legacy_http == 200 else []
            legacy_stub = legacy_http == 200 and not posture
            if legacy_http != 200:
                problems.append("legacy host http=%s" % legacy_http)
            elif not legacy_stub:
                problems.append("legacy host did not serve the stub naming %s" % target)
                problems.extend(posture)
        rows.append({"legacy_path": legacy, "file": rel, "target": target,
                     "target_http": live, "legacy_http": legacy_http,
                     "legacy_stub": legacy_stub, "ok": not problems, "problems": problems})
        if problems:
            fails.append(rows[-1])
        if not a.quiet:
            print(f"{'ok ' if not problems else 'FAIL'} {legacy:<42} legacy={legacy_http} "
                  f"target={live} {target}"
                  + ("" if not problems else "  " + "; ".join(problems)))

    # EXCLUDE CONTRACT — an exclusion is a promise, and the promise has a trigger.
    # site-0144 (2026-12-11): the manifest excluded /rfi-100032851/ with the reason "no counterpart on
    # olcontrol.com yet ... move only when a true duplicate exists". The duplicate shipped — /en/services/
    # rfi-100032851.html answers 200 — and nobody noticed for a day, because a reason written in prose is
    # never re-read while a URL keeps working. An excluded URL now declares WHERE its duplicate would
    # appear; the gate probes those URLs and fails the moment one answers. Being live is not the same as
    # being right: a page whose copy exists on the apex keeps splitting its own authority.
    for entry in doc.get("exclude", []):
        checks = entry.get("duplicate_check") or []
        for url in checks:
            code = None if a.no_live else probe(url)
            if code is not None and code == 200:
                fails.append({"exclude": entry["legacy"], "problems": [
                    f"duplicate now exists: {url} answers 200 — the exclusion's own trigger fired, "
                    f"so this URL belongs in rows, not in exclude"]})
                if not a.quiet:
                    print(f"FAIL {entry['legacy']} excluded, but {url} answers 200")

    for rel in doc.get("remove", []):
        if os.path.exists(os.path.join(ROOT, rel)):
            fails.append({"file": rel, "problems": ["should have been removed from the published root"]})
            if not a.quiet:
                print(f"FAIL {rel} still present")

    # FILES — a published file is a URL too, and it cannot carry a canonical and cannot 301. site-0277
    # (2026-12-12): 72 of them were served and the sweep below skipped all of them, so /llms.txt answered
    # 200 for months naming its own retired host 8 times. Each file now declares a disposition and the gate
    # checks the one it declares:
    #   delegate  — cannot redirect; must point at `target` and must cite its own host ZERO times
    #   duplicate — a byte-identical copy of an apex document; both must serve the same sha256
    #   unique    — only this host has it; `duplicate_check` URLs must NOT answer 200 (an armed trigger)
    #   keep      — deliberate prose on this host; must be 200 and must cite its own host zero times
    #   internal  — an asset the pages load, never a document a reader is asked to open
    files = doc.get("files", [])
    file_rows = []
    for entry in files:
        rel = entry["path"]
        disp = entry["disposition"]
        path = os.path.join(ROOT, rel)
        problems = []
        if not os.path.exists(path):
            problems.append("declared in the map but not published")
        code, body = (None, b"")
        if not a.no_live:
            code, body = fetch(legacy_host + "/" + rel)
            if code != 200:
                problems.append(f"live http={code}")
        text = ""
        if os.path.exists(path) and not rel.lower().endswith((".png", ".ico", ".jpg", ".webp", ".gz", ".zip")):
            with open(path, "rb") as fh:
                text = fh.read(MAX_FILE_BYTES).decode("utf-8", "replace")
        if disp == "delegate":
            target = entry.get("target", "")
            problems.extend(delegate_posture(text, target))
            if not a.no_live:
                tc = probe(target)
                if tc != 200:
                    problems.append(f"delegate target http={tc} {target}")
        elif disp == "duplicate":
            apex = entry.get("apex", "")
            local_sha = hashlib.sha256(open(path, "rb").read()).hexdigest() if os.path.exists(path) else ""
            apex_code, apex_body = (None, b"")
            if not a.no_live:
                apex_code, apex_body = fetch(apex)
                apex_sha = hashlib.sha256(apex_body).hexdigest() if apex_code == 200 else ""
                if apex_code != 200:
                    problems.append(f"apex copy http={apex_code} {apex}")
                elif apex_sha != local_sha:
                    problems.append(f"apex copy differs: local {local_sha[:12]} != apex {apex_sha[:12]}")
        elif disp == "unique":
            for url in entry.get("duplicate_check", []):
                if a.no_live:
                    continue
                c = probe(url)
                if c == 200:
                    problems.append(f"duplicate now exists: {url} answers 200 — the trigger fired, "
                                    f"so this file belongs beside its apex copy")
        elif disp == "keep":
            n = self_citations(text)
            if n:
                problems.append(f"cites its own retired host {n}x — a file cannot 301, "
                                f"so every citation here resolves to the surface we are retiring")
        elif disp != "internal":
            problems.append(f"unknown disposition {disp!r}")
        file_rows.append({"path": rel, "disposition": disp, "http": code,
                          "ok": not problems, "problems": problems})
        if problems:
            fails.append(file_rows[-1])
        if not a.quiet:
            print(f"{'ok ' if not problems else 'FAIL'} {rel:<52} {disp:<9} live={code}"
                  + ("" if not problems else "  " + "; ".join(problems)))

    # SWEEP — every file in the published root must be described: an HTML file by a row, an exclusion or
    # ALLOWED_UNMAPPED; anything else by a `files` entry or a declared prefix. Before site-0277 only the
    # .html branch existed, which is precisely how 72 served files stayed invisible.
    known = {r["legacy"] for r in doc["rows"]} | {e["legacy"] for e in doc.get("exclude", [])}
    declared = {e["path"] for e in files}
    prefixes = [p["prefix"] for p in doc.get("file_prefixes", [])]
    unmapped = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d != ".git"]
        for name in filenames:
            rel = os.path.relpath(os.path.join(dirpath, name), ROOT).replace(os.sep, "/")
            if rel in ALLOWED_UNMAPPED:
                continue
            if name.endswith(".html"):
                if legacy_of(rel) not in known:
                    unmapped.append(rel)
                continue
            if rel in declared or any(rel.startswith(pref) for pref in prefixes):
                continue
            unmapped.append(rel)
    for rel in sorted(unmapped):
        fails.append({"file": rel, "problems": ["unmapped: no row, no `files` entry and no declared prefix "
                                                "in legacy-301-map.json, but the published root serves it"]})
        if not a.quiet:
            print(f"FAIL {rel} serves a URL the map does not describe")

    summary = {"rows": len(rows), "failures": len(fails),
               "targets_200": sum(1 for r in rows if r["target_http"] == 200),
               "legacy_200": sum(1 for r in rows if r["legacy_http"] == 200),
               "legacy_stub_ok": sum(1 for r in rows if r["legacy_stub"]),
               "files_checked": len(file_rows),
               "files_ok": sum(1 for f in file_rows if f["ok"]),
               "unmapped_files": len(unmapped),
               "legacy_host": legacy_host,
               "live_probed": not a.no_live}
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump({"summary": summary, "rows": rows, "files": file_rows, "failures": fails}, fh, indent=1)
    if not a.quiet:
        print(json.dumps(summary))
        if fails:
            print("FAILURES:\n" + json.dumps(fails, indent=1)[:3000])
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
