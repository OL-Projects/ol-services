#!/usr/bin/env python3
"""Machine-checkable accessibility audit for a PDF.

    python3 pdf_a11y_audit.py file.pdf [--json]

What this is: a fast, deterministic screen for the failures that are visible in the file itself —
no text layer, untagged structure, no document title, no language, images with no alt text.

What this is NOT: a conformance determination. PDF/UA and WCAG conformance include reading order,
semantics, table headers and logical structure, which a byte-level screen cannot certify. Anyone
claiming conformance from this output would be misrepresenting it — that risk is exactly why the
report says a failed PDF is a repriced defect, not a sale.

Exit codes: 0 = no high-severity findings, 1 = at least one high-severity finding, 2 = unreadable.
"""
import json
import re
import sys
import zipfile

try:
    from pypdf import PdfReader
except ImportError:  # pragma: no cover
    PdfReader = None

HIGH, MEDIUM, LOW = "high", "medium", "low"


def _text(pdf_path):
    """Extractable characters via PyMuPDF, or None if it is unavailable."""
    try:
        import fitz
    except ImportError:
        return None
    try:
        doc = fitz.open(pdf_path)
        total = sum(len(page.get_text("text").strip()) for page in doc)
        doc.close()
        return total
    except Exception:
        return None


def _alt_placement(pdf_path):
    """Classify every image placement by the marked-content sequence that encloses it.

    Why this exists: a decorative image correctly placed inside an /Artifact sequence needs no
    /Alt. Counting raw image XObjects therefore reports a defect where there is none — measured
    on 60 real federal tender PDFs, 2,327 of 2,527 image placements (92%) were /Artifact-marked
    headers and rules. Alt text is only required for images that are CONTENT: those inside a
    /Figure sequence, and those placed outside any marked-content sequence at all (which are a
    structure defect in their own right, because nothing in the tree claims them).
    """
    try:
        import fitz
    except ImportError:
        return None
    try:
        doc = fitz.open(pdf_path)
    except Exception:
        return None
    bdc_dict = re.compile(rb"/([A-Za-z0-9_.+-]+)\s*<<[^<>]{0,400}?>>\s*BDC")
    bdc_bare = re.compile(rb"/([A-Za-z0-9_.+-]+)\s+BDC")
    bmc = re.compile(rb"/([A-Za-z0-9_.+-]+)\s+BMC")
    emc = re.compile(rb"EMC")
    img = re.compile(rb"/([A-Za-z0-9_.+-]+)\s+Do")
    res = {"images": 0, "artifact": 0, "figure": 0, "unmarked": 0, "figures_with_alt": 0}
    try:
        for page in doc:
            data = b""
            try:
                for x in page.get_contents():
                    data += doc.xref_stream(x)
            except Exception:
                continue
            events = []
            for m in bdc_dict.finditer(data):
                events.append((m.start(), "bdc", m.group(1).decode("latin-1")))
            for m in bdc_bare.finditer(data):
                if not any(abs(m.start() - p) < 2 for p, k, _ in events):
                    events.append((m.start(), "bdc", m.group(1).decode("latin-1")))
            for m in bmc.finditer(data):
                events.append((m.start(), "bdc", m.group(1).decode("latin-1")))
            for m in emc.finditer(data):
                events.append((m.start(), "emc", None))
            for m in img.finditer(data):
                events.append((m.start(), "do", m.group(1).decode("latin-1")))
            events.sort(key=lambda t: t[0])
            stack = []
            for _, kind, name in events:
                if kind == "bdc":
                    stack.append(name)
                elif kind == "emc":
                    if stack:
                        stack.pop()
                else:
                    res["images"] += 1
                    if "Artifact" in stack:
                        res["artifact"] += 1
                    elif "Figure" in stack:
                        res["figure"] += 1
                    else:
                        res["unmarked"] += 1
        # How many /Figure structure elements actually carry /Alt.
        cat = doc.pdf_catalog()
        st = doc.xref_get_key(cat, "StructTreeRoot")
        if st and st[0] == "xref":
            seen = set()

            def walk(x, depth=0):
                if x in seen or depth > 60:
                    return
                seen.add(x)
                try:
                    obj = doc.xref_object(x, compressed=True)
                except Exception:
                    return
                if re.search(r"/S\s*/Figure", obj) and "/Alt" in obj:
                    res["figures_with_alt"] += 1
                k = doc.xref_get_key(x, "K")
                if not k or k[0] == "null":
                    return
                for tok in re.findall(r"(\d+) 0 R", k[1]):
                    walk(int(tok), depth + 1)

            walk(int(st[1].split()[0]))
    finally:
        doc.close()
    return res


def audit(path):
    findings = []

    def add(sev, code, wcag, detail):
        findings.append({"severity": sev, "code": code, "wcag": wcag, "detail": detail})

    if PdfReader is None:
        return {"error": "pypdf not installed", "findings": [], "path": path}

    try:
        reader = PdfReader(path)
    except Exception as exc:
        return {"error": f"cannot open: {exc}", "findings": [], "path": path}

    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception:
            add(HIGH, "encrypted", "1.3.1", "PDF is encrypted; content may not be machine-readable")
            return {"path": path, "pages": 0, "findings": findings}

    pages = len(reader.pages)
    root = reader.trailer.get("/Root", {})
    try:
        root = root.get_object()
    except Exception:
        pass

    # 1. Tagged structure — the foundation of PDF/UA.
    mark_info = root.get("/MarkInfo")
    marked = False
    try:
        marked = bool(mark_info.get_object().get("/Marked")) if mark_info else False
    except Exception:
        marked = False
    if not marked:
        add(HIGH, "not_tagged", "1.3.1 / PDF/UA",
            "No /MarkInfo /Marked true — the document has no logical structure tree, so assistive "
            "technology cannot determine reading order or semantics")

    # 2. Text layer — a scanned document has none.
    chars = _text(path)
    if chars is not None:
        if chars == 0:
            add(HIGH, "no_text_layer", "1.4.5 / 1.1.1",
                "No extractable text on any page — this is an image-only scan and is unusable by a "
                "screen reader without OCR")
        elif chars < 40 * max(pages, 1):
            add(MEDIUM, "sparse_text", "1.4.5",
                f"Only {chars} extractable characters across {pages} page(s) — likely image-heavy")

    # 3. Document title.
    try:
        meta = reader.metadata or {}
        title = (meta.get("/Title") or "").strip()
    except Exception:
        title = ""
    if not title:
        add(MEDIUM, "no_title", "2.4.2",
            "Document has no /Title in its metadata, so the viewer tab and screen-reader announcement "
            "fall back to the filename")

    # 4. Document language.
    lang = root.get("/Lang")
    if not lang:
        add(MEDIUM, "no_lang", "3.1.1",
            "No /Lang declared — a screen reader will guess the pronunciation language and may read "
            "French text with English phonetics")

    # 5. Images and alternative text — judged from where each image is PLACED, not from raw
    #    image XObjects. A decorative image correctly marked as an /Artifact needs no /Alt;
    #    only content images (inside a /Figure sequence, or claimed by no marked content at all)
    #    require it. Counting XObjects reported a defect on files that had none.
    alt = _alt_placement(path)
    images, with_alt = 0, 0
    if alt:
        images = alt["images"]
        with_alt = alt["figures_with_alt"]
        if marked:
            if alt["unmarked"]:
                add(HIGH if alt["unmarked"] > 5 else MEDIUM, "images_unmarked", "1.3.1",
                    f"{alt['unmarked']} of {alt['images']} image placement(s) sit outside any "
                    "marked-content sequence — neither in the structure tree nor marked as an "
                    "artifact, so assistive technology cannot classify them")
            lacking = alt["figure"] - min(alt["figure"], alt["figures_with_alt"])
            if lacking > 0:
                add(HIGH if lacking > 5 else MEDIUM, "images_without_alt", "1.1.1",
                    f"{lacking} of {alt['figure']} image(s) inside a /Figure sequence have no "
                    f"/Alt text ({alt['figures_with_alt']} Figure element(s) in the tree carry one)")
        # When the document is untagged the structure defect is already reported above;
        # alt status is then unknown rather than wrong, so it is not counted again.
        alt["decorative_exempt"] = alt["artifact"]

    # 6. Outline for longer documents.
    try:
        outline = reader.outline
    except Exception:
        outline = []
    if pages >= 20 and not outline:
        add(LOW, "no_outline", "2.4.5",
            f"{pages}-page document with no bookmarks/outline to navigate by")

    high = [f for f in findings if f["severity"] == HIGH]
    return {
        "path": path,
        "pages": pages,
        "tagged": marked,
        "extractable_chars": chars,
        "title": title or None,
        "language": str(lang) if lang else None,
        "images": images,
        "images_with_alt": with_alt,
        "images_artifact": (alt or {}).get("artifact", 0),
        "images_in_figure": (alt or {}).get("figure", 0),
        "images_unmarked": (alt or {}).get("unmarked", 0),
        "findings": findings,
        "verdict": "FAIL" if high else ("REVIEW" if findings else "NO MACHINE-DETECTED ISSUES"),
        "note": "Machine-checkable screen only — NOT a conformance determination.",
    }


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    path = argv[0]
    result = audit(path)
    if "--json" in argv:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        if result.get("error"):
            print(f"ERROR: {result['error']}")
            return 2
        print(f"{result['path']}\n  pages: {result['pages']}   tagged: {result['tagged']}   "
              f"text chars: {result['extractable_chars']}   verdict: {result['verdict']}")
        for f in result["findings"]:
            print(f"  [{f['severity']:6s}] {f['code']:20s} WCAG {f['wcag']}")
            print(f"           {f['detail']}")
        if not result["findings"]:
            print("  no machine-detectable issues (this is not proof of conformance)")
        print(f"\n  {result['note']}")
    return 1 if result.get("verdict") == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
