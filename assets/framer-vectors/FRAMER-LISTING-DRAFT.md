# Framer Marketplace listing draft — "Procurement & Estimating Icons" (L26 attack unit)

Status: ASSET BUILT, NOT SUBMITTED. Framer's publish form (framer.com/marketplace ->
Creator -> New Vector Set) is a browser upload the agent cannot drive headlessly —
no API found for it (checked framer's help docs this session; the flow is
manual: zip upload + fields in a web form). This file is the paste-ready
listing so the next human-present tick (or the owner) can submit in <5 minutes.

## What was produced (real artifact, verified this tick)
- 24 line icons, 24x24 viewBox, single stroke-width 1.5, `stroke="currentColor"`,
  round caps/joins — same convention as the top-selling page-1 packs measured
  in L26 research (coolicons, Nordic Line Icons, Hue Icons).
- Theme: procurement / construction estimating (hard-hat, blueprint, crane,
  invoice, calculator, gavel, checklist, excavator, ruler, toolbox, clipboard,
  contract, bar-chart, calendar-flag, envelope, flag-pin, shield-check,
  document-stack, level, scaffolding, tape-measure-roll, budget-coin,
  signature, measuring-tape).
- Every file passed `xmllint --noout` (0 failures) and macOS Quick Look
  rendered a thumbnail from `hard-hat.svg` without error — visual sanity,
  not just XML sanity.
- Packaged: `procurement-estimating-icons.zip` (8,698 bytes), individual
  previews in `preview/*.svg`, `manifest.json` lists all 24 names + a
  content hash per icon.
- Script that generated them: `/tmp/make_icon_pack.py` (reproducible, no
  external assets, no scraped source — original path data).

## Listing fields (paste into the Framer "New Vector Set" form)
- **Name:** Procurement & Estimating Icons
- **Byline:** 24 line icons for construction, bidding & contract workflows
- **Category:** Vectors (icon set)
- **Price:** $9 USD (anchored on L26's measured mode: 11/34 page-1 paid vector
  sets price at exactly $5, next cluster at $9 — $9 sits above the median
  pack but well under the $34 max, and the niche subject (procurement/
  construction) has no competing pack on page 1 of the 34 counted)
- **File:** `procurement-estimating-icons.zip`
- **Description draft:**
  > 24 stroke-based line icons built for construction bidding, procurement
  > and contract-management UI: hard hat, blueprint, crane, invoice,
  > calculator, gavel, checklist, excavator, ruler, ... Consistent 24x24
  > grid, 1.5px stroke, `currentColor` so they recolor with your theme.
  > SVG format, Figma/Framer-ready, MIT-style free-use license for
  > commercial and personal projects.
- **License suggestion:** free-use for commercial + personal (standard
  practice on Framer's paid vector packs per the pricing page measured
  in L26 research — buyers expect unrestricted use at this price point)

## Why this and not a template
Framer's own publish-gate research (L26, 2026-11-30) found templates need a
live Framer site with a Preview URL + Remix URL — a design-canvas artifact
the agent cannot produce headlessly. A vector set is a flat .zip upload
through the identical unreviewed form, so it is the one product in this
family an agent can actually manufacture end to end.

## What still needs a human
1. Framer account login (support@olcontrol.com credential) to open the
   Creator dashboard — no API, must be a browser session.
2. Upload the zip, paste the fields above, click Submit (Framer's own docs:
   "Templates are published immediately... no review process").
3. Payment settings: needs a connected Lemon Squeezy/Stripe account (Framer
   does not process marketplace payments itself — confirmed in L26
   research) — this is the same company-KYC gate blocking every other
   priced rail in the portfolio. Until that account exists, list price
   can still be set; checkout will fail for a buyer until KYC is live, so
   do NOT submit live until payment settings works, or the first buyer
   hits a broken checkout and the listing's reviews start negative.

## Next actor
Non-heartbeat session (or owner) with a few minutes of browser access:
log into Framer as support@olcontrol.com, submit this listing. If no
Lemon Squeezy/Stripe is connected yet, hold submission until L26's payment
blocker clears rather than publishing a listing that cannot take money.
