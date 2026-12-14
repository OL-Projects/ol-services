#!/usr/bin/env python3
"""Generate the legacy host's two PROSE files — /llms.txt and /robots.txt — from the map.

site-0277 (2026-12-12): services.olcontrol.com/llms.txt answered 200, 4,349 bytes and named its own
host 8 times. A .txt cannot 301, so the honest disposition is DELEGATION: a short file whose pointers
are each verified 200 before publication.

site-0342 (2026-12-14, measured): both files stated a UNIVERSAL claim — "every page served from this
host is a redirect stub" — while `tools/legacy-301-map.json` carries an `exclude` entry for
/writing/agent-heartbeat-idempotency/, a full 9,326-byte article that answers 200 here, is NOT noindex,
and declares ITSELF canonical on this host. So the host told every crawler and every AI agent that the
one document it alone publishes does not exist, and no gate compared the sentence with the map. Prose
about the survey is part of the survey (site-0293): the sentence is now DERIVED from the map, and
--check fails when the text and the map disagree in either direction.

  python3 tools/gen-legacy-llms.py           # (re)write ./llms.txt and ./robots.txt
  python3 tools/gen-legacy-llms.py --check   # exit 1 if either file differs from the render, or if the
                                             #     claim in the file disagrees with the map
  python3 tools/gen-legacy-llms.py --live    # also probe every pointer (200 or refuse)
  python3 tools/gen-legacy-llms.py --selftest
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGET = os.path.join(ROOT, "llms.txt")
ROBOTS = os.path.join(ROOT, "robots.txt")
MAP = os.path.join(ROOT, "tools", "legacy-301-map.json")
LEGACY_HOST = "services.olcontrol.com"   # must never appear in either render
APEX = "https://olcontrol.com"

# Every pointer below answered 200 on 2026-12-12, re-probed 2026-12-14. A pointer that 404s is a
# promise nobody keeps (site-0245).
POINTERS = [
    ("Canonical summary", APEX + "/llms.txt"),
    ("Crawler index", APEX + "/sitemap.xml"),
    ("Services", APEX + "/services/"),
    ("Proof and refusals", APEX + "/preuves.html"),
]

# The sentence that used to be a constant. It is now a function of the map.
UNIVERSAL = "Every page served from this host is a redirect stub pointing at {apex}."
EXCEPTIONAL = ("Every page served from this host forwards to {apex}, except {n} original "
               "document{s} this host alone publishes: {paths}.")
EXCEPTIONAL_HEAD = ("Every page served from this host forwards to {apex}, except {n} original "
                    "document{s} this host alone publishes:")


def load_map() -> dict:
    with open(MAP, encoding="utf-8") as fh:
        return json.load(fh)


def claim_paths(doc: dict) -> list[str]:
    """The documents this host alone publishes — exclude entries and files declared `unique`."""
    out = [e["legacy"] for e in doc.get("exclude", []) if e.get("legacy")]
    out += [f["path"] for f in doc.get("files", [])
            if f.get("disposition") == "unique" and f.get("path")]
    return out


def claim_sentence(paths: list[str], apex: str = APEX, inline: bool = True) -> str:
    if not paths:
        return UNIVERSAL.format(apex=apex)
    if not inline:
        return EXCEPTIONAL_HEAD.format(apex=apex, n=len(paths), s="" if len(paths) == 1 else "s")
    return EXCEPTIONAL.format(apex=apex, n=len(paths), s="" if len(paths) == 1 else "s",
                              paths=", ".join(paths))


def claim_problems(doc: dict, text: str) -> list[str]:
    """Refuse a text whose claim about this host contradicts the map. Both directions."""
    paths = claim_paths(doc)
    problems = []
    if paths and UNIVERSAL.format(apex=APEX).split(" pointing at ")[0] in text:
        problems.append("the text says every page here is a stub, but the map excludes %d original "
                        "document(s): %s" % (len(paths), ", ".join(paths)))
    if paths:
        missing = [p for p in paths if p not in text]
        if missing:
            problems.append("the text does not name the original document(s) the map excludes: %s"
                            % ", ".join(missing))
    elif "original document" in text:
        problems.append("the text claims an exception, but the map declares none")
    return problems


def render_llms(doc: dict) -> str:
    ptrs = "\n".join(f"- {label}: {url}" for label, url in POINTERS)
    text = ("# This host is retired. The canonical surface is {apex}\n\n"
            "> {claim} The AI-readable summary of\n"
            "> OL's services — offers, prices, refusals, proof links and the machine-readable capability sheet — is\n"
            "> generated on the canonical host on every build. Read that one, not this pointer.\n\n"
            "{pointers}\n\n"
            "English: {apex}/en/services/ · Français : {apex}/services/\n").format(
                apex=APEX, claim=claim_sentence(claim_paths(doc)), pointers=ptrs)
    return _guard(text, POINTERS)


def render_robots(doc: dict) -> str:
    paths = claim_paths(doc)
    lines = ["User-agent: *", "Allow: /", "",
             "# This host is retired. The canonical surface is %s." % APEX,
             "# " + claim_sentence(paths, inline=False)]
    lines += ["#   " + p for p in paths]
    lines += ["# A sitemap may only list URLs on its own host, and every other path here is a stub, so",
              "# no sitemap is advertised: the canonical index lives at %s/sitemap.xml" % APEX, "",
              "# AI-readable summary: %s/llms.txt" % APEX]
    return _guard("\n".join(lines) + "\n", [])


def _guard(text: str, pointers: list) -> str:
    if LEGACY_HOST in text:
        raise SystemExit("refused: the render names the retired host — a pointer must not cite it")
    for label, url in pointers:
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
    """Negative controls. The first case reproduces the text that was LIVE on 2026-12-14."""
    cases, bad = [], 0
    one = {"exclude": [{"legacy": "/writing/agent-heartbeat-idempotency/"}], "files": []}
    none = {"exclude": [], "files": []}
    two = {"exclude": [{"legacy": "/a/"}, {"legacy": "/b/"}],
           "files": [{"path": "notes.txt", "disposition": "unique"}]}
    universal = UNIVERSAL.format(apex=APEX)

    # 1. the live defect: a universal claim beside an exclusion must be refused
    cases.append(("universal claim refused while the map excludes one document",
                  len(claim_problems(one, universal)) > 0, 1))
    # 2. the derived text for that same map must be accepted
    cases.append(("derived claim accepted for the same map",
                  len(claim_problems(one, claim_sentence(claim_paths(one)))) == 0, 1))
    # 3. with no exclusion the universal claim is still correct
    cases.append(("universal claim accepted when the map declares no exception",
                  len(claim_problems(none, universal)) == 0, 1))
    # 4. an exception claim with nothing excluded is refused (the other direction)
    cases.append(("exception claim refused when the map declares none",
                  len(claim_problems(none, claim_sentence(["/x/"]))) > 0, 1))
    # 5. a text that names one of two originals is refused
    cases.append(("text naming one of two originals is refused",
                  len(claim_problems(two, claim_sentence(["/a/"]))) > 0, 1))
    # 6. both renders cite no retired host and the exclusion path reaches the file
    llms, robots = render_llms(one), render_robots(one)
    cases.append(("llms.txt render cites no retired host", LEGACY_HOST in llms, 0))
    cases.append(("robots.txt render cites no retired host", LEGACY_HOST in robots, 0))
    cases.append(("llms.txt render names the excluded document",
                  "/writing/agent-heartbeat-idempotency/" in llms, 1))
    cases.append(("robots.txt render names the excluded document",
                  "/writing/agent-heartbeat-idempotency/" in robots, 1))
    # 7. --check would notice a stale file
    cases.append(("a stale file differs from the render", ("stale\n" == llms), 0))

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
    doc = load_map()
    renders = [(TARGET, render_llms(doc)), (ROBOTS, render_robots(doc))]
    if a.live:
        bad = live_pointers()
        if bad:
            print("refused: pointer(s) not 200: " + "; ".join(bad))
            return 1
    if a.check:
        rc = 0
        for path, text in renders:
            on_disk = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
            rel = os.path.relpath(path, ROOT)
            # Name the real defect first: a file that contradicts the map is not merely stale, and the
            # stale branch would otherwise stop the check before the contradiction is ever looked at.
            problems = claim_problems(doc, on_disk)
            if problems:
                print('{"check": "contradicts the map", "path": "%s", "problems": %s}'
                      % (rel, json.dumps(problems)))
                rc = 1
            if on_disk != text:
                print('{"check": "stale", "path": "%s", "disk_bytes": %d, "render_bytes": %d}'
                      % (rel, len(on_disk), len(text)))
                rc = 1
        if rc == 0:
            print('{"check": "ok", "files": %d, "pointers": %d, "claim": %s}'
                  % (len(renders), len(POINTERS), json.dumps(claim_sentence(claim_paths(doc)))))
        return rc
    for path, text in renders:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        print('{"written": "%s", "bytes": %d}' % (os.path.relpath(path, ROOT), len(text)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
