#!/usr/bin/env python3
"""Screen the tender documents a government publishes TODAY for machine-checkable
accessibility failures.

    python3 tender_a11y_survey.py openTenderNotice.csv [--limit 30] [--out survey.json]

Why this exists: the Accessibility remediation lane (L16) is legally-driven demand, but the
argument "your documents are inaccessible" is worthless as a claim and strong as a measurement.
This takes the live CanadaBuys open-tender feed, follows the PDF attachments the buyers attached
to notices that are open right now, and runs the same screen (pdf_a11y_audit.audit) on each file.

What is measured: /MarkInfo/Marked, extractable text per page, /Title, /Lang, images without /Alt.
What is NOT measured: reading order, semantics, table headers, logical structure. This is a screen,
not a conformance determination, and the report must say so.

Output records provenance for every file: URL, sha256, byte size, page count. Anyone can re-download
the identical bytes and get the identical verdict.
"""
import argparse
import csv
import hashlib
import io
import json
import os
import re
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pdf_a11y_audit  # noqa: E402

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
MAX_BYTES = 30 * 1024 * 1024


def candidates(csv_path):
    """Unique PDF attachments on notices, newest notice first."""
    raw = open(csv_path, encoding="utf-8-sig", errors="replace").read()
    rows = list(csv.DictReader(io.StringIO(raw)))
    seen, out = set(), []
    for r in rows:
        att = r.get("attachment-piecesJointes-eng") or ""
        for url in re.findall(r"https?://[^\s;,]+", att):
            u = url.strip()
            if not u.lower().endswith((".pdf", ".pd")) and ".pdf" not in u.lower():
                continue
            if u in seen:
                continue
            seen.add(u)
            out.append({
                "url": u,
                "solicitation": r.get("solicitationNumber-numeroSollicitation") or "",
                "title": (r.get("title-titre-eng") or "").strip(),
                "entity": (r.get("contractingEntityName-nomEntitContractante-eng") or "").strip(),
                "published": (r.get("publicationDate-datePublication") or "").strip(),
                "closing": (r.get("tenderClosingDate-appelOffresDateCloture") or "").strip(),
            })
    out.sort(key=lambda d: d["published"], reverse=True)
    return out


def fetch(url, dest):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=45) as resp:
        data = resp.read(MAX_BYTES + 1)
        ctype = resp.headers.get("Content-Type", "")
    if len(data) > MAX_BYTES:
        raise ValueError("larger than 30 MB")
    if not data[:5] == b"%PDF-":
        raise ValueError(f"not a PDF (Content-Type {ctype!r}, first bytes {data[:5]!r})")
    with open(dest, "wb") as fh:
        fh.write(data)
    return data


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--limit", type=int, default=30)
    ap.add_argument("--out", default="survey.json")
    ap.add_argument("--dir", default="cache/tender-a11y")
    args = ap.parse_args(argv)

    os.makedirs(args.dir, exist_ok=True)
    cands = candidates(args.csv)[: args.limit]
    results, errors = [], []
    for i, c in enumerate(cands, 1):
        name = f"{i:02d}.pdf"
        dest = os.path.join(args.dir, name)
        rec = dict(c)
        try:
            data = fetch(c["url"], dest)
            rec["bytes"] = len(data)
            rec["sha256"] = hashlib.sha256(data).hexdigest()
            a = pdf_a11y_audit.audit(dest)
            if a.get("error"):
                raise ValueError(a["error"])
            rec.update({
                "pages": a["pages"], "tagged": a["tagged"], "title": a["title"],
                "language": a["language"], "images": a["images"],
                "images_with_alt": a["images_with_alt"],
                "verdict": a["verdict"], "local": dest,
                "codes": sorted({f["code"] for f in a["findings"]}),
            })
            results.append(rec)
            print(f"{i:02d} {rec['verdict']:<26} p={rec['pages']:<3} "
                  f"{(','.join(rec['codes']) or '-')[:52]:<52} {c['solicitation'][:18]}")
        except Exception as exc:  # noqa: BLE001
            rec["error"] = str(exc)
            errors.append(rec)
            print(f"{i:02d} ERROR {exc} ({c['url'][-60:]})")
        time.sleep(0.4)

    n = len(results)
    fail = [r for r in results if r["verdict"] == "FAIL"]
    review = [r for r in results if r["verdict"] == "REVIEW"]
    clean = [r for r in results if r["verdict"].startswith("NO MACHINE")]
    summary = {
        "screened": n,
        "downloaded_but_unreadable": len(errors),
        "fail": len(fail),
        "review": len(review),
        "no_machine_detected_issues": len(clean),
        "not_tagged": sum("not_tagged" in r["codes"] for r in results),
        "no_text_layer": sum("no_text_layer" in r["codes"] for r in results),
        "no_title": sum("no_title" in r["codes"] for r in results),
        "no_lang": sum("no_lang" in r["codes"] for r in results),
        "images_without_alt": sum("images_without_alt" in r["codes"] for r in results),
        "distinct_buyers": len({r["entity"] for r in results}),
        "pages_total": sum(r["pages"] for r in results),
    }
    out = {"source": args.csv, "generated": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
           "summary": summary, "results": results, "errors": errors}
    with open(args.out, "w") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
    print("\n" + json.dumps(summary, indent=2))
    print(f"\nwrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
