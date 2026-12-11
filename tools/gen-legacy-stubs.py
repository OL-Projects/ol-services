#!/usr/bin/env python3
"""Render one forward stub per row of tools/legacy-301-map.json.

Why this exists: services.olcontrol.com is a retired host. Every URL it still answers must forward to
its live counterpart on olcontrol.com. GitHub Pages cannot emit a 301 (no server config, no edge
rules on a project site), so the strongest thing the host can do is a 200 document that (1) names the
destination in a canonical, (2) forwards immediately by meta refresh and location.replace, and (3)
states the destination in readable text for anything that will not run script.

One map file is the single source of truth. Hand-editing 40 stub files is how a map rots.

  python3 tools/gen-legacy-stubs.py            # write/refresh every stub
  python3 tools/gen-legacy-stubs.py --check     # exit 1 if any stub on disk differs from the map
"""
from __future__ import annotations

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAP = os.path.join(ROOT, "tools", "legacy-301-map.json")

TEMPLATE = """<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="robots" content="noindex,follow">
<link rel="canonical" href="{target}">
<meta http-equiv="refresh" content="0; url={target}">
<meta property="og:url" content="{target}">
<script>location.replace("{target}" + location.search + location.hash);</script>
<style>
  body {{ font: 16px/1.55 -apple-system, "Helvetica Neue", Arial, sans-serif; color: #10161a;
         background: #f4f1e9; margin: 0; display: grid; place-items: center; min-height: 100vh; }}
  main {{ max-width: 46ch; padding: 32px; }}
  p {{ color: #586470; }}
  a {{ color: #b34422; text-decoration: none; border-bottom: 1px solid currentColor;
       overflow-wrap: anywhere; word-break: break-word; }}
  @media (prefers-color-scheme: dark) {{
    body {{ background: #10161a; color: #f4f1e9; }}
    p {{ color: #9aa7b3; }}
    a {{ color: #e5774f; }}
  }}
</style>
</head>
<body>
<main>
  <p><strong>OL.</strong></p>
  <h1 style="font-size:22px;letter-spacing:-.02em;margin:0 0 10px">{h1}</h1>
  <p>{body}</p>
  <p><a href="{target}">{cta} {target} &rarr;</a></p>
</main>
</body>
</html>
"""

FR = dict(title="Page déplacée — OL",
          h1="Cette page vit maintenant sur olcontrol.com",
          body="Les services OL forment une seule surface : <strong>olcontrol.com</strong>. "
               "Vous êtes redirigé vers la page équivalente de la division Services.",
          cta="Continuer vers")
EN = dict(title="Page moved — OL",
          h1="This page now lives on olcontrol.com",
          body="OL services are one surface: <strong>olcontrol.com</strong>. "
               "You are being forwarded to the equivalent page in the Services division.",
          cta="Continue to")


def file_for(legacy: str) -> str:
    """legacy URL path -> file inside the published root."""
    if legacy in ("/", ""):
        return "index.html"
    if legacy.endswith("/"):
        return legacy.strip("/") + "/index.html"
    return legacy.lstrip("/")


def render(legacy: str, target: str, lang: str | None = None) -> str:
    # A row may name its own language. site-0144 (2026-12-11): /rfi-100032851/ lived at the root but its
    # content and its destination are English; the path-prefix rule alone would hand an English reader a
    # French "Page déplacée" on the hop. Path prefix stays the default; the row wins when it knows better.
    lang = lang or ("en-CA" if legacy.startswith("/en/") else "fr-CA")
    words = EN if lang == "en-CA" else FR
    return TEMPLATE.format(lang=lang, target=target, **words)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    doc = json.load(open(MAP, encoding="utf-8"))
    rows = doc["rows"]
    excluded = {e["legacy"] for e in doc.get("exclude", [])}

    seen, changed, stale = set(), [], []
    for r in rows:
        legacy, target = r["legacy"], r["target"]
        lang = r.get("lang")
        if lang not in (None, "en-CA", "fr-CA"):
            print(f"BAD LANG {legacy} -> {lang}", file=sys.stderr)
            return 2
        if legacy in seen:
            print(f"DUPLICATE ROW {legacy}", file=sys.stderr)
            return 2
        seen.add(legacy)
        if legacy in excluded:
            print(f"REFUSED: {legacy} is in the exclude list (live unique content) — not writing", file=sys.stderr)
            return 2
        if not target.startswith("https://olcontrol.com/"):
            print(f"BAD TARGET {legacy} -> {target}", file=sys.stderr)
            return 2
        path = os.path.join(ROOT, file_for(legacy))
        want = render(legacy, target, lang)
        have = open(path, encoding="utf-8").read() if os.path.exists(path) else None
        if have == want:
            continue
        if a.check:
            stale.append(file_for(legacy))
            continue
        os.makedirs(os.path.dirname(path) or ROOT, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(want)
        changed.append(file_for(legacy))

    for rel in doc.get("remove", []):
        p = os.path.join(ROOT, rel)
        if os.path.exists(p):
            if a.check:
                stale.append("REMOVE:" + rel)
            else:
                os.remove(p)
                changed.append("REMOVE:" + rel)

    if a.check:
        if stale:
            print("STALE:\n  " + "\n  ".join(stale))
            return 1
        print(f"OK — {len(rows)} legacy URLs, every stub matches the map")
        return 0
    print(f"wrote {len(changed)} file(s) from {len(rows)} map rows")
    for c in changed:
        print("  " + c)
    return 0


if __name__ == "__main__":
    sys.exit(main())
