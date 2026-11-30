/* OL — document metadata fixer (browser-side, nothing uploaded).
 *
 * Narrow by design: sets /Title, /Lang (catalog) and /DisplayDocTitle, the three failures a
 * byte-level screen finds in most government PDFs. It does NOT and cannot fix reading order,
 * table headers, tagged structure or alt text — those need authoring tools and human judgement,
 * and every page that embeds this file says so.
 *
 * Written as a plain global so the same code path can be exercised in Node (see
 * test/pdfmeta.test.js) — the test must run the exact function the browser runs, not a twin.
 */
(function (root) {
  "use strict";

  function clean(s, max) {
    s = String(s == null ? "" : s).replace(/\s+/g, " ").trim();
    return s.length > max ? s.slice(0, max - 1) + "\u2026" : s;
  }

  // Title guess from a filename, only as a default the human can overwrite.
  function titleFromName(name) {
    var base = String(name || "").replace(/^.*[\\/]/, "").replace(/\.pdf$/i, "");
    base = base.replace(/[_+\-]+/g, " ").replace(/\s+/g, " ").trim();
    if (!base) return "";
    return base.charAt(0).toUpperCase() + base.slice(1);
  }

  /**
   * @param pdfLib  the pdf-lib namespace (PDFLib)
   * @param bytes   Uint8Array of the source PDF
   * @param opts    {title, language, displayDocTitle}
   * @returns {Promise<{bytes: Uint8Array, applied: string[]}>}
   */
  async function olFixPdfMeta(pdfLib, bytes, opts) {
    opts = opts || {};
    var doc = await pdfLib.PDFDocument.load(bytes, {
      ignoreEncryption: true,
      updateMetadata: false,
      throwOnInvalidObject: false
    });

    // Measured 2026-11-30 on two real federal tender PDFs (permission-encrypted, empty user
    // password): pdf-lib loads them under ignoreEncryption but DISCARDS every change on save, and
    // the existing /Title comes out empty. Silently returning a worse file is the one outcome a
    // repair tool must never produce, so protected input is refused with a reason instead.
    if (doc.isEncrypted) {
      var err = new Error("PROTECTED");
      err.code = "PROTECTED";
      throw err;
    }

    var applied = [];
    var title = clean(opts.title, 300);
    if (title) {
      doc.setTitle(title);
      applied.push("/Title");
    }
    var lang = clean(opts.language, 35);
    if (lang && /^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$/.test(lang)) {
      doc.setLanguage(lang);
      applied.push("/Lang");
    }
    if (opts.displayDocTitle !== false) {
      doc.catalog.getOrCreateViewerPreferences().setDisplayDocTitle(true);
      applied.push("/DisplayDocTitle");
    }
    // Say who touched it, so the file is not silently anonymous after the edit.
    doc.setProducer("OL metadata fixer");
    doc.setModificationDate(new Date());

    var out = await doc.save({ useObjectStreams: false, addDefaultPage: false });
    return { bytes: out, applied: applied };
  }

  root.olFixPdfMeta = olFixPdfMeta;
  root.olTitleFromName = titleFromName;
  if (typeof module !== "undefined" && module.exports) {
    module.exports = { olFixPdfMeta: olFixPdfMeta, titleFromName: titleFromName };
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
