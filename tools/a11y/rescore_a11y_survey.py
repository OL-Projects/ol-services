#!/usr/bin/env python3
"""Re-score an existing tender a11y survey using the corrected pdf_a11y_audit.py, without
re-downloading anything. Preserves provenance (url, sha256, bytes) from the original survey
and only recomputes the audit fields (tagged/title/language/images/codes/verdict).

    python3 rescore_a11y_survey.py survey-in.json survey-out.json
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pdf_a11y_audit  # noqa: E402


def main():
    in_path, out_path = sys.argv[1], sys.argv[2]
    data = json.load(open(in_path))
    results = []
    for r in data["results"]:
        local = r["local"]
        a = pdf_a11y_audit.audit(local)
        if a.get("error"):
            r["error"] = a["error"]
            continue
        r = dict(r)
        r.update({
            "pages": a["pages"], "tagged": a["tagged"], "title": a["title"],
            "language": a["language"], "images": a["images"],
            "images_with_alt": a["images_with_alt"],
            "images_artifact": a.get("images_artifact", 0),
            "images_in_figure": a.get("images_in_figure", 0),
            "images_unmarked": a.get("images_unmarked", 0),
            "verdict": a["verdict"],
            "codes": sorted({f["code"] for f in a["findings"]}),
        })
        results.append(r)

    n = len(results)
    fail = [r for r in results if r["verdict"] == "FAIL"]
    review = [r for r in results if r["verdict"] == "REVIEW"]
    clean = [r for r in results if r["verdict"].startswith("NO MACHINE")]
    summary = {
        "screened": n,
        "downloaded_but_unreadable": data["summary"]["downloaded_but_unreadable"],
        "fail": len(fail),
        "review": len(review),
        "no_machine_detected_issues": len(clean),
        "not_tagged": sum("not_tagged" in r["codes"] for r in results),
        "no_text_layer": sum("no_text_layer" in r["codes"] for r in results),
        "no_title": sum("no_title" in r["codes"] for r in results),
        "no_lang": sum("no_lang" in r["codes"] for r in results),
        "images_without_alt": sum("images_without_alt" in r["codes"] for r in results),
        "images_unmarked": sum("images_unmarked" in r["codes"] for r in results),
        "distinct_buyers": len({r["entity"] for r in results}),
        "pages_total": sum(r["pages"] for r in results),
    }
    out = dict(data)
    out["summary"] = summary
    out["results"] = results
    out["correction"] = ("2026-11-30: re-scored with pdf_a11y_audit.py's corrected alt-text "
                          "classifier, which judges alt status from the marked-content sequence "
                          "enclosing each image placement (decorative /Artifact exempt, /Figure "
                          "content requires /Alt, unmarked placements flagged as a structure gap) "
                          "instead of counting raw image XObjects. The prior count double-counted "
                          "decorative headers/rules as missing alt text.")
    json.dump(out, open(out_path, "w"), indent=2, ensure_ascii=False)
    print(json.dumps(summary, indent=2))
    print(f"wrote {out_path}")


if __name__ == "__main__":
    main()
