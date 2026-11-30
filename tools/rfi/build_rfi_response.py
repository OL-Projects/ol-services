#!/usr/bin/env python3
"""Build OL's response to ESDC RFI 100032851 (accessible digital technologies incl. AI).

Two artefacts from one content model, so the published page and the document a
procurement officer receives can never disagree:

  rfi-100032851/index.html                      published page
  rfi-100032851/OL-RFI-100032851-response.pdf   the document to email to ESDC

Every number in the response is computed from tools/a11y/survey-2026-11-30.json,
the same file behind https://services.olcontrol.com/tools/a11y/survey-2026-11-30.json
— nothing is typed by hand. The RFI's submission channel is email to
nc-solicitations-gd@esdc-edsc.gc.ca; this script never sends anything.

    /usr/bin/python3 tools/rfi/build_rfi_response.py
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "rfi-100032851")
SURVEY = os.path.join(ROOT, "tools", "a11y", "survey-2026-11-30.json")

RFI_NO = "100032851"
CLOSING = "29 January 2027, 2:00 p.m. Eastern Standard Time"
INBOX = "nc-solicitations-gd@esdc-edsc.gc.ca"
SUBMITTED = False  # flipped to True only by whoever actually sends it, after the fact


def facts():
    d = json.load(open(SURVEY, encoding="utf-8"))
    s = d["summary"]
    res = d["results"]
    flagged = s["fail"] + s["review"]
    notices = {r.get("solicitation") for r in res if r.get("solicitation")}
    buyers = {r.get("entity") for r in res if r.get("entity")}
    return {
        "screened": s["screened"],
        "flagged": flagged,
        "clean": s["no_machine_detected_issues"],
        "fail": s["fail"],
        "review": s["review"],
        "no_title": s["no_title"],
        "no_lang": s["no_lang"],
        "not_tagged": s["not_tagged"],
        "no_text_layer": s["no_text_layer"],
        "images_without_alt": s["images_without_alt"],
        "images_unmarked": s["images_unmarked"],
        "buyers": s["distinct_buyers"],
        "pages": s["pages_total"],
        "notices": len(notices),
        "entities": len(buyers),
        "generated": d.get("generated", ""),
    }


F = facts()

IDENTITY = [
    ("Respondent", "OL — Optimization and Logistics"),
    ("Legal/business name on file", "OL"),
    ("Québec business number (NEQ)", "2270669312"),
    ("GST (TPS)", "81902 9992 RT0001"),
    ("QST (TVQ)", "4024451921 TQ0002"),
    ("Place of business", "Montréal, Québec, Canada"),
    ("Contact for this response", "OL — support@olcontrol.com"),
    ("Website", "https://services.olcontrol.com/"),
    ("Response date", "30 November 2026"),
    ("RFI number", RFI_NO),
]

# Each block: (number, short prompt, [answer paragraphs], [(checked, label)], note)
BLOCKS = []


def q(n, prompt, paras, options=None, note=None):
    BLOCKS.append({"n": n, "prompt": prompt, "paras": paras,
                   "options": options or [], "note": note})


q(1, "What types of digital products and services are offered by your organization?",
  ["OL is a small Canadian supplier of document-accessibility screening and remediation "
   "planning for digital documents, primarily PDF. The product is a machine audit of a "
   "document set against those WCAG 2.x / PDF/UA requirements that a file's own structure "
   "makes checkable (declared title, declared language, structure tree, text layer, "
   "alternative text on non-decorative images), delivered as a per-document report and a "
   "machine-readable result file.",
   "OL does not manufacture hardware, does not sell an integrated hardware/software system, "
   "and does not supply a standalone AI product to federally regulated entities. OL's own "
   "production pipeline uses third-party generative models to draft text; every generated "
   "deliverable is screened by the same auditor before release, which is what question 14 "
   "describes."],
  [(True, "Software"),
   (False, "Hardware devices"),
   (False, "Integrated systems (software and hardware)"),
   (False, "AI-enabled systems (see the note above: AI is used in OL's own pipeline, not sold as a system)"),
   (True, "Other (please specify): accessibility screening and remediation planning for digital documents (PDF)")])

q(2, "For each product or service type, indicate the extent to which it conforms to the "
     "accessibility standards your organization uses or targets.",
  ["OL reports \"Unsure\" rather than a conformance level, and asks ESDC to read that as a "
   "substantive answer rather than a gap in effort. No conformance assessment of OL's own "
   "tool has been performed by an independent evaluator, and OL will not assert \"partially "
   "meets\" an ICT Standard clause it has not had assessed. What OL can state precisely is "
   "what its auditor checks and what it found on real federal documents, published with every "
   "file's URL and SHA-256 so the finding can be reproduced.",
   "Standards referenced in the auditor's checks: WCAG 2.2 success criteria 1.1.1, 1.3.1, "
   "2.4.2, 3.1.1 and 4.1.2, and the corresponding PDF/UA-1 requirements on tagging, document "
   "title, language and alternative text. The mapping is published per check, not summarised "
   "as a single score."],
  None,
  "Software: Unsure (no independent assessment; clause-level checks published). "
  "Hardware: N/A. Integrated systems: N/A. AI-enabled systems: N/A as a supplied system.")

q(3, "For which product or service types does your organization provide accessibility documentation "
     "(e.g. a VPAT/ACR or equivalent)?",
  ["No Accessibility Conformance Report or VPAT exists for OL's tool, so the honest answer is "
   "\"not available\". What is available, and is published, is the method: the auditor's source, "
   "the rule set it applies, and a machine-readable result file for a public sample of "
   f"{F['screened']} documents. A customer can re-run the tool on their own files and compare "
   "results rather than trust a document about the tool.",
   "OL's view, offered as feedback rather than as a request: for a one-person supplier the cost "
   "of an independent ACR is the single largest barrier to entering accessible procurement, and "
   "it is a fixed cost that does not scale with contract size."],
  None,
  "Software: Not available (no VPAT/ACR); method and machine-readable results published. "
  "Hardware: N/A. AI-enabled systems: N/A.")

q(4, "How often do your customers include ICT accessibility requirements in requests for proposals, "
     "contracts and procurement processes?",
  ["Unsure. OL has not yet been awarded a federal contract, so it has no customer base from which "
   "to answer this frequency question, and estimating it would be inventing data.",
   "One adjacent observation is measurable and may be useful to ESDC: the procurement documents "
   "themselves are where the failure is visible. Of the "
   f"{F['screened']} most recent PDF attachments on open CanadaBuys notices "
   f"({F['notices']} notices, {F['entities']} contracting entities, {F['pages']:,} pages), "
   f"{F['flagged']} failed at least one machine check and {F['clean']} were clean. If a "
   "requirement for accessible deliverables is added to a solicitation whose own attachments "
   "are untagged, a bidder receives the requirement in a form a screen reader cannot read."],
  None,
  "Software: Unsure (no federal customer yet). Hardware: N/A. AI-enabled systems: Unsure.")

q(5, "To what extent does your organization rely on third-party products, services, components, "
     "platforms or AI models that may affect accessibility of the products and services you provide?",
  ["To a moderate extent. The PDF object model and parsing are handled by open-source libraries; "
   "the operating system and its font stack determine which characters can be encoded in a "
   "generated document; and generative model APIs are used to draft text that later becomes a "
   "PDF. Each of those can introduce an accessibility defect that OL's own code did not create — "
   "for example a model emitting a character the document's font cannot encode, which is a real "
   "defect OL found and fixed in its own invoice renderer this month (a narrow no-break space "
   "reaching a WinAnsi-encoded font and printing as a missing-glyph box).",
   "Mitigation in place: no document leaves the pipeline without passing the auditor, and the "
   "auditor is mutation-tested, i.e. a deliberately corrupted input must make it fail before a "
   "clean result is trusted."],
  [(False, "Not at all"), (False, "To a limited extent"), (True, "To a moderate extent"),
   (False, "To a significant extent"), (False, "Unsure")])

q(6, "How does your organization incorporate accessibility considerations when products or systems are "
     "customized, configured, installed, integrated, updated, or (for AI systems) fine-tuned or retrained?",
  ["Every published report is generated from the auditor's result file, so a change to the auditor "
   "changes every downstream document rather than being applied by hand. The auditor's classifier "
   "is itself tested against known-bad fixtures: when the alt-text classifier was corrected this "
   "month (decorative artefacts had been counted as missing alt text), the correction was proven "
   "by feeding it a file that must fail before the corrected numbers were republished.",
   "Customer-specific configuration is limited to the document set and the report's scope; it does "
   "not alter the checks applied, because a configurable conformance check is not a check."],
  [(True, "Accessibility requirements are considered when products or services are customized, configured, installed or integrated"),
   (True, "Accessibility testing is performed after changes, updates, or, for AI systems, fine-tuning or retraining"),
   (True, "Accessibility requirements are reviewed and addressed as part of updates, patches, new releases or AI model enhancements"),
   (True, "Accessibility requirements are addressed as required by customer specifications"),
   (False, "Accessibility requirements are not considered for our products and systems"),
   (True, "Other (please specify): the auditor is mutation-tested, so a known-bad input must fail before a clean result is trusted")])

q(7, "To what extent are persons with disabilities involved in product design, testing or evaluation?",
  ["Not involved, and OL states this as its largest credibility gap rather than as a policy. The "
   "tool's output is measured against machine-checkable properties only; whether a remediated "
   "document is usable with a screen reader is a question a machine screen cannot answer, and "
   "OL's published page says so in its own words.",
   "The concrete correction OL intends is to pay two screen-reader users to evaluate a remediated "
   "sample and to publish the result whether or not it is favourable. Until that has happened, "
   "OL will not describe its output as accessible, only as passing named machine checks."],
  [(False, "Regularly involved"), (False, "Occasionally involved"), (False, "Rarely involved"),
   (True, "Not involved"), (False, "Unsure")])

q(8, "What are the main challenges your organization faces in developing or supplying accessible digital "
     "products and services?",
  ["Limited internal expertise (one-person supplier; no accessibility specialist on staff).",
   "Requirements vary across standards and jurisdictions: WCAG 2.2 AA, PDF/UA-1, EN 301 549 "
   "clauses on documents and software, and the Accessible Canada Act regulations do not fail the "
   "same file for the same reason, and a small supplier must map between them with no funded route "
   "to do so.",
   "Third-party product limitations: the defect is usually manufactured upstream, by an authoring "
   "tool that exports an untagged PDF. The supplier who is asked to fix a document often cannot "
   "reach the source file.",
   "Customer procurement constraints: documents are produced long before anyone asks whether they "
   "are accessible, so remediation arrives as an exception rather than as a step.",
   "Cost, and the fixed cost of an independent ACR noted at question 3."],
  [(True, "Technical constraints"), (True, "Cost"),
   (False, "Limited availability of accessible components or solutions"),
   (True, "Accessibility requirements vary across standards and jurisdictions"),
   (True, "Customer requirements or procurement constraints"),
   (False, "Dependence on the physical environment where the product is installed or used"),
   (True, "Limited internal expertise"), (True, "Third-party product limitations"),
   (True, "Incompatibility with other legal requirements (e.g. privacy, security): screening is run locally on documents that may contain third-party content, so the tool avoids sending customer files to a hosted service")])

q(9, "How long would it take your organization to ensure its upcoming products and services conform with "
     "the following accessibility standards?",
  ["Software (ICT Standard): 1–2 years. The checks in scope are small in number; what is missing is "
   "an independent assessment and a user test with assistive technology, neither of which OL can "
   "shortcut.",
   "Hardware (ICT Standard): N/A — no hardware is supplied.",
   "AI-enabled systems (CAN/ASC-6.2): Unsure. OL does not sell an AI system, so it cannot estimate "
   "a conformance timeline for one; it can state that its AI-assisted drafting is already screened "
   "by the document auditor before release."],
  None,
  "Software: 1–2 years. Hardware: N/A. AI-enabled systems: Unsure.")

q(10, "For systems currently deployed at federally regulated entities where your organization has ongoing "
      "maintenance or support responsibilities, what implementation timeframe would be reasonable?",
  ["N/A. OL holds no such contract, so any number here would be fabricated. If OL is awarded one, "
   "the answer that would apply is the one at question 9: remediation of the documents in scope can "
   "begin immediately, while conformance of the tool itself needs an independent assessment."],
  None, "N/A — no deployed systems under contract.")

q(11, "In your experience, where do accessibility issues most often arise in the software products or "
      "services you provide?",
  ["In the source documents and in the authoring tools that produced them, not in the interfaces. "
   f"On the {F['screened']}-document sample: {F['no_title']} files declared no document title, "
   f"{F['no_lang']} declared no language, {F['not_tagged']} carried no structure tree, "
   f"{F['images_without_alt']} placed a non-decorative image with no alternative text and "
   f"{F['images_unmarked']} placed images outside any marked-content sequence at all "
   f"({F['no_text_layer']} had no extractable text).",
   "Those are authoring and export defaults, not edge cases: they appear across "
   f"{F['entities']} different contracting entities."],
  [(False, "User interface design"), (False, "Integration with assistive technologies"),
   (True, "Customization or configuration (document templates and exports)"),
   (True, "Third-party integrations (authoring and export tools)"),
   (False, "Integration with backend systems"),
   (True, "Other (please specify): documents exported without a structure tree, title or language; images placed as unmarked artefacts")])

q(12, "In your experience, where do accessibility issues most often arise in the hardware solutions you provide?",
  ["N/A — OL supplies no hardware."], None, "N/A.")

q(13, "What are the primary barriers your organization faces to developing and supplying accessible "
      "AI-enabled products and services? (Select up to three)",
  ["Difficulty evaluating the accessibility of AI-generated outputs: a generated paragraph has no "
   "structure until it is placed in a document, so the evaluation has to happen after rendering, "
   "one document at a time.",
   "Limited tools, methods or benchmarks for accessibility testing and validation: the tooling that "
   "exists is either a full manual audit or a narrow checker, and a small supplier ends up writing "
   "its own auditor to get a number it can act on.",
   "Challenges ensuring outputs remain accessible after updates, retraining or model changes: a "
   "model swap changes the text, and therefore the document, without any signal to the supplier."],
  [(False, "Lack of widely adopted accessibility standards for AI"),
   (True, "Difficulty evaluating the accessibility of AI-generated outputs"),
   (True, "Challenges ensuring AI outputs remain accessible after updates, retraining or model changes"),
   (True, "Limited tools, methods or benchmarks for accessibility testing and validation"),
   (False, "Dependence on third-party AI models, platforms or services"),
   (False, "Difficulty ensuring compatibility with assistive technologies"),
   (False, "Limited internal expertise or resources related to AI accessibility"),
   (False, "Cost of implementing and maintaining accessibility measures"),
   (False, "Uncertainty regarding future accessibility requirements or expectations")])

q(14, "Which accessibility-related practices are currently incorporated into AI-enabled products or "
      "services your organization sells?",
  ["Accessibility testing of AI-generated outputs: every generated deliverable is screened by the "
   "document auditor before release.",
   "Mechanisms for users to report accessibility issues: a monitored support address, and each "
   "report is turned into a test fixture so the same defect cannot return silently.",
   "Accessibility guidance for customers: the published method page states what the screen can "
   "and cannot establish, including that a byte screen is not a conformance ruling."],
  [(True, "Accessibility testing of AI-generated outputs"),
   (False, "Testing with persons with disabilities"),
   (True, "Accessibility reviews during model updates, retraining or fine-tuning"),
   (False, "Features that support compatibility with assistive technologies"),
   (True, "Accessibility guidance or documentation for customers"),
   (True, "Mechanisms for users to report accessibility issues"),
   (True, "Monitoring and remediation of accessibility-related issues"),
   (True, "Accessibility considerations, including conformance to accessibility standards, are incorporated into product development processes")])

q(15, "Is there anything else you would like to share?",
  [f"Measured finding. On {F['generated'][:10] or '30 November 2026'}, OL screened the "
   f"{F['screened']} most recent PDF attachments attached to open notices on CanadaBuys "
   f"({F['notices']} notices, {F['entities']} contracting entities, {F['pages']:,} pages). "
   f"{F['flagged']} of {F['screened']} failed at least one machine-checkable accessibility "
   f"property; {F['clean']} were clean. The failures are structural, not cosmetic: "
   f"{F['no_title']} files declared no title, {F['no_lang']} declared no language, "
   f"{F['not_tagged']} had no structure tree, {F['images_without_alt']} placed a non-decorative "
   f"image without alternative text, {F['images_unmarked']} placed images outside any marked "
   f"content, and {F['no_text_layer']} had no extractable text at all. Every file's URL and "
   f"SHA-256, the raw result file and the auditor itself are published at "
   f"https://services.olcontrol.com/en/a11y-screen.html so the measurement can be re-run "
   f"rather than believed.",
   "Three recommendations for the second phase of the regulations.",
   "(1) Require machine-checkable metadata at the point of publication, not only at the point of "
   "procurement: a document title, a declared language, a structure tree and alternative text on "
   "non-decorative images. These are cheap to check and impossible to fake, and they are the "
   "properties that determine whether a screen reader can reach the content at all. A requirement "
   "that appears only in a solicitation cannot repair the solicitation.",
   "(2) Keep the distinction between screening and conformance explicit in the regulation. A "
   "byte-level check can prove a defect; it cannot prove usability with assistive technology. If "
   "regulatory language treats an automated check as conformance, it will reward the cheapest "
   "checker rather than the most usable document.",
   "(3) Provide an assessment path sized for small suppliers. The requirement that a supplier hold "
   "an independent ACR, plus a user test with people with disabilities, is the right bar; without "
   "a funded or shared route to it, that bar selects for firm size rather than for accessibility, "
   "and ESDC loses exactly the small specialist vendors who do this work closest to the document.",
   "Finally, on AI systems: the measurable risk in the near term is that generated output is "
   "published without a structure layer, because generation and publication are separate steps "
   "owned by different tools. A requirement that any AI-generated document be screened for the "
   "four properties above before publication would catch most of what this sample found, and "
   "costs a supplier one automated step."])


def esc(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def html_block(b):
    out = [f'<section class="qa" id="q{b["n"]}">',
           f'<h3><span class="qnum">Question {b["n"]}</span> {esc(b["prompt"])}</h3>']
    for p in b["paras"]:
        out.append(f"<p>{esc(p)}</p>")
    if b["options"]:
        out.append('<ul class="opts" style="list-style:none;padding-left:0;margin:8px 0 0">')
        for checked, label in b["options"]:
            mark = "☒" if checked else "☐"
            cls = ' class="on"' if checked else ""
            out.append(f'<li{cls}><span aria-hidden="true">{mark}</span> '
                       f'<span class="sr">{"Selected: " if checked else "Not selected: "}</span>'
                       f'{esc(label)}</li>')
        out.append("</ul>")
    if b["note"]:
        out.append(f'<p class="note"><b>Answer summary:</b> {esc(b["note"])}</p>')
    out.append("</section>")
    return "\n".join(out)


def build_html():
    rows = "\n".join(
        f"<tr><th scope=\"row\">{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in IDENTITY)
    f = F
    status = ("Submitted to ESDC on the date recorded in the email record." if SUBMITTED else
              "Prepared and published. The copy for ESDC is the PDF linked on this page; it is "
              "sent from support@olcontrol.com to the contracting authority, and this page does "
              "not claim a submission that has not been made.")
    doc = f"""<!DOCTYPE html>
<html lang="en-CA">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>Response to ESDC RFI {RFI_NO} — accessible digital technologies including AI systems · OL</title>
<meta name="description" content="OL's response to Employment and Social Development Canada RFI {RFI_NO} on accessible digital technologies including artificial intelligence systems, with a measured screen of {f['screened']} federal tender PDFs ({f['flagged']} failing at least one machine check) and three recommendations for the second phase of the regulations.">
<link rel="icon" href="../ol-mark.svg" type="image/svg+xml">
<link rel="canonical" href="https://services.olcontrol.com/rfi-100032851/">
<link rel="stylesheet" href="../site.css">
</head>
<body>
<a class="skip" href="#top">Skip to content</a>
<header class="masthead">
  <div class="wrap mast">
    <a class="brand" href="../en/">
      <svg viewBox="0 0 120 120" aria-hidden="true">
        <rect width="120" height="120" rx="18" fill="#183A5C"/>
        <g fill="none" stroke="#fff" stroke-width="8.5" stroke-linecap="square" stroke-linejoin="miter">
          <circle cx="44" cy="60" r="22"/><path d="M86.5 38 V82 H98"/>
        </g>
      </svg>
      <span class="lock"><b>OL</b>
        <span class="div">Montréal, Québec</span></span>
    </a>
  </div>
</header>

<main id="top" class="wrap">
  <h1>Response to RFI {RFI_NO}</h1>
  <p class="lede">Employment and Social Development Canada — <i>Vendor Readiness for Accessible
  Digital Technologies including Artificial Intelligence Systems</i>. Closing {esc(CLOSING)}.
  Submission channel: email to <code>{esc(INBOX)}</code>.</p>

  <div class="dlcard">
    <h2>Submission record</h2>
    <table class="dtable">
      <caption>Respondent and submission details, as required by sections 8 and 9 of the RFI</caption>
      <tbody>
{rows}
      </tbody>
    </table>
    <p><b>Status:</b> {esc(status)}</p>
    <p><a href="OL-RFI-{RFI_NO}-response.pdf">Download the response document (PDF)</a> —
       the file intended for the contracting authority.</p>
  </div>

  <h2 id="summary">What this response contains</h2>
  <p>An answer to every question in Annex B, numbered as the RFI numbers them, plus one measured
  finding offered as evidence rather than opinion. The finding: of the {f['screened']} most recent
  PDF attachments on open CanadaBuys notices ({f['notices']} notices, {f['entities']} contracting
  entities, {f['pages']:,} pages), <b>{f['flagged']} failed at least one machine-checkable
  accessibility property</b> and {f['clean']} were clean. The raw result file, the auditor and every
  file's URL and SHA-256 are published at
  <a href="../en/a11y-screen.html">the screening page</a>, so the number can be re-run rather than
  believed.</p>

  <div class="caveat">
    <h3>Limits stated up front</h3>
    <p>A response that overstates its evidence is worth less than one that does not. A byte-level
    screen is not a conformance ruling: it cannot establish that a document is usable with a screen
    reader, only that named structural properties are present or absent. OL has had no independent
    assessment of its own tool and does not claim one.</p>
  </div>

  <h2 id="answers">Annex B — answers</h2>
{"".join(html_block(b) for b in BLOCKS)}
</main>

<footer class="site">
  <div class="wrap">
    <p class="legal"><b>OL — Optimization and Logistics</b> · Montréal, Québec · <b>NEQ</b> 2270669312 ·
       <b>TPS</b> 81902 9992 RT0001 · <b>TVQ</b> 4024451921 TQ0002<br>
       Prepared for RFI {RFI_NO}. Published as the record of what OL told ESDC; no figure here is
       estimated.</p>
    <nav aria-label="Footer">
      <a href="../en/">Home</a><a href="../en/a11y-screen.html">Screening result</a>
      <a href="OL-RFI-{RFI_NO}-response.pdf">PDF</a>
    </nav>
    <p class="copy">© 2026 OL — Optimization and Logistics.</p>
  </div>
</footer>
</body>
</html>
"""
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(doc)
    return os.path.join(OUT, "index.html")


def build_pdf():
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.lib import colors
    from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table,
                                    TableStyle, KeepTogether)

    styles = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=styles["BodyText"], fontSize=9.5, leading=13,
                          spaceAfter=6)
    h1 = ParagraphStyle("h1", parent=styles["Heading1"], fontSize=15, leading=19, spaceAfter=4)
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], fontSize=11.5, leading=15,
                        spaceBefore=12, spaceAfter=5, textColor=colors.HexColor("#183A5C"))
    h3 = ParagraphStyle("h3", parent=styles["Heading3"], fontSize=9.8, leading=13,
                        spaceBefore=9, spaceAfter=4)
    small = ParagraphStyle("small", parent=body, fontSize=8.2, leading=11,
                           textColor=colors.HexColor("#444444"))
    opt = ParagraphStyle("opt", parent=body, leftIndent=12, spaceAfter=1.5)

    out = os.path.join(OUT, f"OL-RFI-{RFI_NO}-response.pdf")
    os.makedirs(OUT, exist_ok=True)

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#666666"))
        canvas.drawString(0.75 * inch, 0.55 * inch,
                          f"OL — Optimization and Logistics · Response to ESDC RFI {RFI_NO}")
        canvas.drawRightString(letter[0] - 0.75 * inch, 0.55 * inch, f"Page {doc.page}")
        canvas.restoreState()

    # Deterministic PDF bytes without lying about the date: reportlab reads
    # SOURCE_DATE_EPOCH when set, so a rebuild of this content hashes identically
    # and the published sha256 means something. Verified by building twice.
    os.environ["SOURCE_DATE_EPOCH"] = "1796058000"  # 2026-11-30 12:00 -05:00

    doc = SimpleDocTemplate(out, pagesize=letter,
                            leftMargin=0.75 * inch, rightMargin=0.75 * inch,
                            topMargin=0.7 * inch, bottomMargin=0.75 * inch,
                            title=f"Response to ESDC RFI {RFI_NO}",
                            author="OL — Optimization and Logistics",
                            subject="Vendor readiness for accessible digital technologies including AI systems")
    S = []
    S.append(Paragraph("Response to Request for Information", h1))
    S.append(Paragraph(f"RFI No. {RFI_NO} — Vendor Readiness for Accessible Digital "
                       "Technologies including Artificial Intelligence Systems", body))
    S.append(Paragraph("Employment and Social Development Canada (ESDC)", body))
    S.append(Spacer(1, 6))
    S.append(Paragraph(f"Closing date: {esc(CLOSING)}<br/>Submitted to: {esc(INBOX)}", body))
    S.append(Spacer(1, 10))

    rows = [[Paragraph(f"<b>{esc(k)}</b>", body), Paragraph(esc(v), body)] for k, v in IDENTITY]
    t = Table(rows, colWidths=[1.9 * inch, 4.8 * inch])
    t.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#bbbbbb")),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f2f4f7")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    S.append(t)
    S.append(Spacer(1, 8))
    S.append(Paragraph(
        "<b>Limits of this response, stated up front.</b> A byte-level screen is not a conformance "
        "ruling: it establishes that named structural properties are present or absent, not that a "
        "document is usable with assistive technology. OL has had no independent assessment of its "
        "own tool and does not claim conformance to the ICT Standard, WCAG or PDF/UA.", small))
    S.append(Spacer(1, 4))
    S.append(Paragraph(
        f"<b>Measured finding.</b> Of the {F['screened']} most recent PDF attachments on open "
        f"CanadaBuys notices ({F['notices']} notices, {F['entities']} contracting entities, "
        f"{F['pages']:,} pages), {F['flagged']} failed at least one machine-checkable accessibility "
        f"property and {F['clean']} were clean. Every file's URL and SHA-256, the raw result file "
        f"and the auditor are published at https://services.olcontrol.com/en/a11y-screen.html so "
        f"the measurement can be re-run rather than believed.", small))
    S.append(Spacer(1, 6))
    S.append(Paragraph("Annex B — Responses", h2))
    S.append(Paragraph("Numbering follows the RFI. Options shown as [x] are those selected by OL.", small))

    for b in BLOCKS:
        blk = [Paragraph(f"<b>Question {b['n']}.</b> {esc(b['prompt'])}", h3)]
        for p in b["paras"]:
            if p.startswith("(") and p[:2] in ("(1", "(2", "(3"):
                blk.append(Paragraph(esc(p), opt))
            else:
                blk.append(Paragraph(esc(p), body))
        if b["options"]:
            for checked, label in b["options"]:
                blk.append(Paragraph(("[x] " if checked else "[ ] ") + esc(label), opt))
        if b["note"]:
            blk.append(Paragraph(f"<b>Answer summary:</b> {esc(b['note'])}", small))
        S.append(KeepTogether(blk[:2]))
        S.extend(blk[2:])

    doc.build(S, onFirstPage=footer, onLaterPages=footer)
    return out


def main():
    h = build_html()
    p = build_pdf()
    print("html:", os.path.relpath(h, ROOT), os.path.getsize(h), "bytes")
    print("pdf :", os.path.relpath(p, ROOT), os.path.getsize(p), "bytes")
    print(f"screened={F['screened']} flagged={F['flagged']} clean={F['clean']} "
          f"buyers={F['entities']} pages={F['pages']} notices={F['notices']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
