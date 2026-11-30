#!/usr/bin/env python3
"""Québec public-works award benchmark, by building component.

WHY THIS EXISTS
---------------
A carnet d'entretien / étude du fonds de prévoyance mandate needs an
order-of-magnitude replacement cost per building component. The published
estimating data (RSMeans, Craftsman) is American. Québec has no public
component-cost table.

It does, however, publish every award: SEAO releases weekly OCDS files under
CC BY 4.0 (Données Québec) carrying the buyer, the work title, the amount and
the award date. This script turns 13 of those weeks into one measured table:
what Québec public bodies actually awarded, by component, with the row-level
evidence attached so any single number can be audited.

WHAT IT IS NOT
--------------
An award total is a SCOPE total, not a unit price. A $120,000 "réfection de la
toiture" is not $120,000 per roof — it is one building's roof. The table is an
order-of-magnitude anchor and a distribution, and the page says so.

CLASSIFICATION IS THE WHOLE RISK
--------------------------------
A keyword pass over award titles over-counts. Two real examples caught while
building this, both now unit-tested:
  * "(chaudière-appalaches)" is a region, not a boiler -> region names are
    stripped before matching.
  * "contrat à exécution sur demande (plomberie)" is a standing offer for an
    unknown volume, not a component job -> standing offers are excluded.
Both are in tools/carnet/test_benchmark.py as negative fixtures, so the guard
can fail.

Usage:
  python3 tools/carnet/build_qc_component_benchmark.py --cache <dir of hebdo_*.json>

Outputs (relative to the repo root, two levels up):
  tools/carnet/qc-component-benchmark-<end>.json   machine-readable table
  carnet.html                                      French page
  en/carnet.html                                   English page
"""

import argparse
import glob
import html
import json
import os
import re
import statistics
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
LICENCE = "CC BY 4.0 — Données Québec / SEAO"
SOURCE_PAGE = "https://www.donneesquebec.ca/recherche/dataset/appel-offres-seao"

# Québec's 17 administrative regions. Stripped from titles before matching,
# because several collide with component vocabulary (Chaudière-Appalaches!).
REGIONS = [
    "bas-saint-laurent", "saguenay", "lac-saint-jean", "capitale-nationale",
    "mauricie", "estrie", "montreal", "montréal", "outaouais",
    "abitibi", "témiscamingue", "temiscamingue", "côte-nord", "cote-nord",
    "nord-du-québec", "nord-du-quebec", "gaspésie", "gaspesie",
    "îles-de-la-madeleine", "iles-de-la-madeleine", "chaudière-appalaches",
    "chaudiere-appalaches", "laval", "lanaudière", "lanaudiere",
    "laurentides", "montérégie", "monteregie", "centre-du-québec",
    "centre-du-quebec",
]

# A standing offer names a trade, not a job. Its amount is a ceiling for an
# unknown volume, so it cannot enter a per-component distribution.
STANDING_OFFER = re.compile(
    r"exécution sur demande|execution sur demande|sur demande"
    r"|contrat de services|contrat de service|services? d'entretien"
    r"|entente.{0,20}service|liste de prix|tarif horaire|à l'heure|a l'heure"
    r"|contrat-cadre|contrat cadre|appels? de service|certification de"
    r"|^contrat (en|de) |^entretien|^les appels"
)

# Utility and road infrastructure: a substation transformer or an autoroute is
# not a building component, and its vocabulary collides with building terms
# ("poste Chaudière" is a Hydro-Québec substation, not a boiler).
INFRA_NOISE = re.compile(
    r"transformateur|poste de (transformation|répartition|sectionnement)"
    r"|\bkv\b|kilovolt|hydro-québec|hydro-quebec|ligne (aérienne|souterraine)"
    r"|autoroute|réseau routier|ponceau|route \d{2,3}\b"
)

# A pure inspection/audit/étude title is a professional service, not a
# component replacement.
SERVICE_ONLY = re.compile(
    r"^\s*(service|services|inspection|étude|etude|audit|expertise|"
    r"planification|gestion|surveillance|analyse|nettoyage|entretien)\b"
)

# A component award must name an INTERVENTION. Titles that only name a trade,
# a certification or a service call have no scope and no comparable amount.
INTERVENTION = re.compile(
    r"remplac|réfection|refection|répar|repar|mise aux normes|mise à niveau"
    r"|mise a niveau|modernis|réhabilit|rehabilit|rénov|renov|remise à neuf"
    r"|remise a neuf|installation|réfection|resurfaç|resurfac|planage"
    r"|réaménagement|reamenagement|ajout|réfection|désamiantage|desamiantage"
)

APOSTROPHES = {"\u2019": "'", "\u2018": "'", "\u02bc": "'", "\u00b4": "'", "`": "'"}
DASHES = {"\u2013": "-", "\u2014": "-", "\u2212": "-", "\u2011": "-"}


def normalize(s):
    """Fold typographic variants so one regex covers them all.

    MEASURED TRAP, 2026-11-30: SEAO titles mix U+2019 with U+0027 and U+2013
    with U+002D. A rule written with a straight apostrophe silently misses
    "services d’entretien" — which is how a $35,039 standing offer entered a
    boiler-replacement distribution on the first run.
    """
    t = (s or "").lower().replace("\u00a0", " ").replace("\u202f", " ")
    for a, b in APOSTROPHES.items():
        t = t.replace(a, b)
    for a, b in DASHES.items():
        t = t.replace(a, b)
    return t

# Component vocabulary. Each entry: (key, label_fr, label_en, pattern).
# ORDER IS A DECISION: the first pattern that matches wins, so the most
# specific component comes first. "Désamiantage de la tuyauterie" is abatement
# work, not a plumbing job, and only the order gets that right.
COMPONENTS = [
    ("amiante", "Désamiantage", "Asbestos abatement",
     r"amiante|désamiantage|desamiantage"),
    ("toiture", "Toiture", "Roofing",
     r"toitur|couverture|bardeau|membrane.{0,25}(toit|étanché|etanche)"),
    ("ascenseur", "Ascenseurs et monte-charges", "Elevators and lifts",
     r"ascenseur|monte-charge|monte-charges|monte-personne|élévateur"),
    ("incendie", "Protection incendie (gicleurs, alarme)", "Fire protection (sprinklers, alarm)",
     r"gicleur|sprinkler|protection incendie|alarme.{0,12}incendie"
     r"|système.{0,15}incendie|systeme.{0,15}incendie"),
    ("chaudiere", "Chaudières et chauffage", "Boilers and heating",
     r"chaudièr|chaudiere|brûleur|bruleur|chauffage|chaufferie|plinthe.{0,15}chauffante"),
    ("cvc", "Ventilation et climatisation", "Ventilation and air conditioning",
     r"\bcvc\b|\bcvca\b|ventilation|climatisation|thermopompe|échangeur d'air"
     r"|echangeur d'air|unité de toit|unite de toit|conduits? d'air"),
    ("fenetres", "Fenêtres et murs-rideaux", "Windows and curtain walls",
     r"fenêtre|fenestration|vitrerie|vitrage|murs?-rideau|mur rideau"),
    ("electrique", "Entrée et distribution électriques", "Electrical service and distribution",
     r"entrée électrique|entree electrique|panneau.{0,20}(électri|electri|distrib)"
     r"|distribution électri|distribution electri|poste de transformation"
     r"|mise aux normes.{0,25}(électri|electri)"),
    ("plomberie", "Plomberie et tuyauterie", "Plumbing and piping",
     r"plomberie|tuyauterie|robinetterie|puisard de sol|colonnes? d'eau"),
    ("maconnerie", "Maçonnerie et réparation de béton", "Masonry and concrete repair",
     r"maçonnerie|maconnerie|béton.{0,25}(répar|repar|fissur)|(répar|repar).{0,25}béton"
     r"|(répar|repar).{0,25}beton|rejointoiement"),
    ("pavage", "Pavage et asphalte", "Paving and asphalt",
     r"pavag|asphalte|enrobé|enrobe|résurfaç|resurfac|planage"),
    ("generatrice", "Génératrices", "Generators",
     r"génér(at|er)atrice|generatrice|groupe électrogène|groupe electrogene"),
]

MIN_SAMPLE = 20  # a component is published only if this many awards carry a value

MONTHS_FR = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
             "août", "septembre", "octobre", "novembre", "décembre"]


def strip_regions(title):
    t = normalize(title)
    for r in REGIONS:
        t = t.replace(r, " ")
    t = re.sub(r"\(([^)]*)\)", lambda m: m.group(0) if len(m.group(1)) > 40 else " ", t)
    return re.sub(r"\s+", " ", t).strip()


def classification_skip(title):
    """Return a reason string when the title must not enter the benchmark."""
    raw = strip_regions(title)
    if STANDING_OFFER.search(raw):
        return "standing offer"
    if INFRA_NOISE.search(raw):
        return "utility/road infrastructure"
    if SERVICE_ONLY.match(raw):
        return "service/inspection only"
    if not INTERVENTION.search(raw):
        return "no intervention in scope"
    return ""


def classify(title):
    """Return the component key for a title, or None."""
    if classification_skip(title):
        return None
    t = strip_regions(title)
    for key, _fr, _en, pat in COMPONENTS:
        if re.search(pat, t):
            return key
    return None


def percentile(sorted_vals, p):
    if not sorted_vals:
        return None
    k = (len(sorted_vals) - 1) * p
    lo = int(k)
    hi = min(lo + 1, len(sorted_vals) - 1)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (k - lo)


def load_releases(cache_dir):
    """Load 13 weekly SEAO files and collapse them to distinct contracts.

    MEASURED TRAP, 2026-11-30: SEAO republishes a contract in every weekly file
    while it is live. Over 13 weeks the 13 files hold 57,341 releases but only
    43,887 distinct ocid, and the SAME contract can appear 11 times. Worse, the
    amount usually appears only in a LATER occurrence, when the award is
    finalised — so dropping duplicates instead of merging them throws away the
    value. Both behaviours are handled here and asserted in the test file.
    """
    files = sorted(glob.glob(os.path.join(cache_dir, "hebdo_*.json")))
    if not files:
        raise SystemExit(f"no hebdo_*.json in {cache_dir}")
    weeks = []
    releases_raw = 0
    by_ocid = {}
    for f in files:
        d = json.loads(Path(f).read_text())
        m = re.search(r"hebdo_(\d{8})_(\d{8})", Path(f).name)
        if m:
            weeks.append((m.group(1), m.group(2)))
        for r in d.get("releases") or []:
            releases_raw += 1
            t = r.get("tender") or {}
            cats = " ".join(t.get("additionalProcurementCategories") or [])
            if t.get("mainProcurementCategory") != "works" and "Travaux de construction" not in cats:
                continue
            value = None
            award_date = ""
            for a in r.get("awards") or []:
                amt = (a.get("value") or {}).get("amount")
                if amt:
                    value = amt
                    award_date = (a.get("date") or "")[:10]
                    break
            docs = t.get("documents") or []
            ocid = r.get("ocid") or r.get("id")
            prev = by_ocid.get(ocid)
            if prev is None:
                by_ocid[ocid] = {
                    "title": t.get("title") or "",
                    "value": value,
                    "date": award_date or (r.get("date") or "")[:10],
                    "buyer": (r.get("buyer") or {}).get("name", ""),
                    "method": t.get("procurementMethod", ""),
                    "url": docs[0].get("url", "") if docs else "",
                    "component": classify(t.get("title") or ""),
                    "seen": 1,
                }
            else:
                prev["seen"] += 1
                if value and not prev["value"]:
                    prev["value"] = value
                    prev["date"] = award_date or prev["date"]
    rows = list(by_ocid.values())
    meta = {"files": files, "weeks": weeks, "releases_raw": releases_raw,
            "distinct_ocid_works": len(rows)}
    return meta, rows


def build(cache_dir, end_label=""):
    meta, rows = load_releases(cache_dir)
    files, weeks = meta["files"], meta["weeks"]
    works = len(rows)
    valued = [r for r in rows if r["value"]]
    components = []
    for key, label_fr, label_en, _pat in COMPONENTS:
        all_rows = [r for r in rows if r["component"] == key]
        vrows = sorted([r["value"] for r in all_rows if r["value"]])
        entry = {
            "key": key,
            "label_fr": label_fr,
            "label_en": label_en,
            "n_awards": len(all_rows),
            "n_valued": len(vrows),
            "published": len(vrows) >= MIN_SAMPLE,
        }
        if vrows:
            entry.update({
                "min": round(vrows[0], 2),
                "p25": round(percentile(vrows, 0.25), 2),
                "median": round(statistics.median(vrows), 2),
                "p75": round(percentile(vrows, 0.75), 2),
                "max": round(vrows[-1], 2),
                "n_under_100k": sum(1 for v in vrows if v < 100000),
            })
        entry["rows"] = sorted(
            [{"t": r["title"], "v": r["value"], "d": r["date"],
              "b": r["buyer"], "u": r["url"]} for r in all_rows if r["value"]],
            key=lambda x: -x["v"])[:40]
        components.append(entry)

    matched = sum(c["n_awards"] for c in components)
    model = {
        "generated": datetime.now().astimezone().isoformat(timespec="seconds"),
        "licence": LICENCE,
        "source": SOURCE_PAGE,
        "weeks_covered": [weeks[0][0], weeks[-1][1]] if weeks else [],
        "n_weekly_files": len(files),
        "releases_raw": meta["releases_raw"],
        "distinct_ocid_works": meta["distinct_ocid_works"],
        "files": [{"file": Path(f).name, "sha256": _sha(f)} for f in files],
        "works_awards": works,
        "works_with_value": len(valued),
        "component_awards": matched,
        "component_awards_with_value": sum(c["n_valued"] for c in components),
        "min_sample": MIN_SAMPLE,
        "components": components,
    }
    return model


def _sha(p):
    import hashlib
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def money(v):
    if v is None:
        return "—"
    return f"{v:,.0f}".replace(",", "\u00a0")


def num(v, lang):
    """Thousands separators in the reader's convention: 1 057 in FR, 1,057 in EN."""
    s = f"{v:,}"
    return s.replace(",", "\u202f") if lang == "fr" else s


def fr_date(iso):
    y, m, d = iso.split("-")
    return f"{int(d)} {MONTHS_FR[int(m)-1]} {y}"


def render(model, lang):
    C = model["components"]
    pub = [c for c in C if c["published"]]
    thin = [c for c in C if not c["published"]]
    start = fr_date(model["weeks_covered"][0][:4] + "-" + model["weeks_covered"][0][4:6] + "-" + model["weeks_covered"][0][6:])
    end = fr_date(model["weeks_covered"][1][:4] + "-" + model["weeks_covered"][1][4:6] + "-" + model["weeks_covered"][1][6:])
    t = {
        "fr": {
            "lang": "fr", "title": "Coûts réels des travaux publics québécois, par composante",
            "h1": "Ce que le Québec a payé, par composante de bâtiment",
            "lede": (f"{num(model['component_awards'], 'fr')} contrats de travaux québécois nommant une composante "
                     f"de bâtiment, dont {num(model['component_awards_with_value'], 'fr')} chiffrés, adjugés entre le {start} "
                     f"et le {end} — la valeur réellement adjugée, tirée des fichiers hebdomadaires du SEAO "
                     f"(licence CC BY 4.0)."),
            "cols": ["Composante", "Contrats", "Chiffrés", "Médiane", "25e centile", "75e centile", "Maximum", "≤ 100 k$"],
            "note_scope": ("<strong>Ce que c'est :</strong> un ordre de grandeur et une distribution, "
                           "pour baliser une étude de fonds de prévoyance ou un carnet d'entretien. "
                           "<strong>Ce que ce n'est pas :</strong> un prix unitaire. Un montant adjugé couvre "
                           "l'étendue du travail décrite au contrat — un toit, une école, un lotissement — "
                           "et non un mètre carré."),
            "note_method": ("Le classement se fait sur le titre du contrat publié par le SEAO. Sont exclus : "
                            "les offres à exécution sur demande (montant plafond pour un volume inconnu), "
                            "les contrats de service ou d'inspection, et les noms de régions administratives "
                            "(« Chaudière-Appalaches » n'est pas une chaudière). Chaque ligne du fichier JSON "
                            "porte le titre, le montant, la date, l'acheteur et le lien vers l'avis."),
            "note_missing": (f"{model['works_awards'] - model['works_with_value']} des {model['works_awards']} "
                             "contrats de travaux distincts ne publient aucun montant et ne peuvent donc pas entrer "
                             "dans une distribution. L'échantillon est celui des contrats chiffrés."),
            "note_dedupe": (f"<strong>Dédoublonnage :</strong> le SEAO republie un contrat dans chaque fichier "
                            f"hebdomadaire tant qu'il est actif — les {model['n_weekly_files']} fichiers contiennent "
                            f"{model['releases_raw']:,} publication(s) pour {model['distinct_ocid_works']:,} contrats "
                            "de travaux distincts, et le montant n'apparaît souvent qu'à la publication la plus "
                            "récente. Les publications sont donc fusionnées par identifiant de contrat, et non "
                            "comptées telles quelles."),
            "thin": "Échantillon insuffisant (moins de {n} contrats chiffrés) — non publié.".format(n=model["min_sample"]),
            "how": ("<h2>Comment l'utiliser</h2><p>Pour une étude de fonds de prévoyance, la médiane d'une "
                    "composante fixe l'ordre de grandeur d'un remplacement complet; l'écart entre le 25e et "
                    "le 75e centile est la fourchette à présenter au syndicat. La liste ligne par ligne permet "
                    "de citer un contrat comparable plutôt qu'une moyenne.</p>"),
            "cta": ("Une étude signée exige un membre de l'OIQ, de l'OAQ, de l'OTPQ ou de l'OEAQ. "
                    "OL ne signe pas l'étude : OL fournit la donnée de coût et la traçabilité des sources "
                    "à celui qui la signe."),
            "contact": "Écrire à support@olcontrol.com",
            "raw": "Données brutes (JSON)",
            "back": "Retour",
        },
        "en": {
            "lang": "en", "title": "What Québec public works actually cost, by component",
            "h1": "What Québec paid, by building component",
            "lede": (f"{num(model['component_awards'], 'en')} Québec construction contracts naming a building component, "
                     f"{num(model['component_awards_with_value'], 'en')} of them priced, awarded between {start} and {end} "
                     f"— the value actually awarded, taken from SEAO's weekly open files (CC BY 4.0)."),
            "cols": ["Component", "Awards", "Priced", "Median", "25th pct", "75th pct", "Maximum", "≤ $100k"],
            "note_scope": ("<strong>What this is:</strong> an order of magnitude and a distribution, to bound a "
                           "reserve-fund study or a maintenance log. <strong>What it is not:</strong> a unit rate. "
                           "An awarded amount covers the scope described in that contract — one roof, one school, "
                           "one subdivision — not a square metre."),
            "note_method": ("Classification is on the contract title SEAO publishes. Excluded: standing offers "
                            "(a ceiling for an unknown volume), service and inspection contracts, and "
                            "administrative region names (“Chaudière-Appalaches” is a region, not a boiler). "
                            "Every row in the JSON carries title, amount, date, buyer and a link to the notice."),
            "note_missing": (f"{model['works_awards'] - model['works_with_value']} of {model['works_awards']} "
                             "distinct works contracts publish no amount and cannot enter a distribution. "
                             "The sample is the priced contracts."),
            "note_dedupe": (f"<strong>De-duplication:</strong> SEAO republishes a contract in every weekly file "
                            f"while it is live — the {model['n_weekly_files']} files hold {model['releases_raw']:,} "
                            f"publications for {model['distinct_ocid_works']:,} distinct works contracts, and the "
                            "amount usually appears only in the most recent publication. Records are therefore "
                            "merged by contract identifier, not counted as published."),
            "thin": "Sample too thin (fewer than {n} priced awards) — not published.".format(n=model["min_sample"]),
            "how": ("<h2>How to use it</h2><p>For a reserve-fund study, a component's median fixes the order of "
                    "magnitude of a full replacement; the 25th–75th percentile spread is the range to put in "
                    "front of a syndicate. The row-level list lets you cite one comparable contract instead "
                    "of an average.</p>"),
            "cta": ("A signed study requires a member of the OIQ, OAQ, OTPQ or OEAQ. OL does not sign the "
                    "study: OL supplies the cost data and the source trail to the professional who does."),
            "contact": "Write to support@olcontrol.com",
            "raw": "Raw data (JSON)",
            "back": "Back",
        },
    }[lang]

    rows_html = []
    for c in pub:
        n_u = c.get("n_under_100k") or 0
        share = (100.0 * n_u / c["n_valued"]) if c["n_valued"] else 0
        rows_html.append(
            "<tr><th scope=\"row\">{lab}</th><td>{n}</td><td>{nv}</td>"
            "<td class=\"num\">{med}</td><td class=\"num\">{p25}</td>"
            "<td class=\"num\">{p75}</td><td class=\"num\">{mx}</td>"
            "<td class=\"num\">{sh:.0f}&#160;%</td></tr>".format(
                lab=html.escape(c["label_" + lang] if "label_" + lang in c else c["label_en"]),
                n=c["n_awards"], nv=c["n_valued"],
                med=money(c.get("median")), p25=money(c.get("p25")),
                p75=money(c.get("p75")), mx=money(c.get("max")), sh=share))
    thin_html = "".join(
        "<li>{lab} — {n} {w}</li>".format(
            lab=html.escape(c["label_" + lang] if "label_" + lang in c else c["label_en"]),
            n=c["n_valued"], w=("contrats chiffrés" if lang == "fr" else "priced awards"))
        for c in thin)

    prefix = "" if lang == "fr" else "../"
    home = "index.html" if lang == "fr" else "../en/index.html"
    raw_name = f"tools/carnet/qc-component-benchmark-{model['weeks_covered'][1]}.json"

    th = "".join('<th scope="col">' + html.escape(c) + "</th>" for c in t["cols"])
    nav_other = "tender-watch.html" if lang == "fr" else "../en/tender-watch.html"
    nav_label = "Veille d'appels d'offres" if lang == "fr" else "Tender watch"
    thin_block = ""
    if thin:
        thin_block = ('<p class="note">' + t["thin"] + "</p><ul>" + thin_html + "</ul>")

    doc = f"""<!doctype html>
<html lang="{t['lang']}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(t['title'])} — OL</title>
<meta name="description" content="{html.escape(t['lede'][:170])}">
<link rel="stylesheet" href="{prefix}site.css">
</head>
<body>
<header class="site"><a class="brand" href="{home}">OL</a>
<nav><a href="{prefix}index.html">Services</a><a href="{nav_other}">{nav_label}</a></nav></header>
<main>
<h1>{html.escape(t['h1'])}</h1>
<p class="lede">{html.escape(t['lede'])}</p>
<p class="muted">{model['licence']} · {model['n_weekly_files']} {"fichiers hebdomadaires" if lang=='fr' else "weekly files"} ·
{num(model['works_awards'], lang)} {"contrats de travaux distincts" if lang=='fr' else "distinct works contracts"} ·
{num(model['works_with_value'], lang)} {"chiffrés" if lang=='fr' else "priced"}</p>
<table class="bench">
<caption>{html.escape(t['lede'])}</caption>
<thead><tr>{th}</tr></thead>
<tbody>
{''.join(rows_html)}
</tbody></table>
<p class="muted">{"Montants en dollars canadiens. Les centiles sont interpolés sur les montants adjugés." if lang=='fr' else "Amounts in Canadian dollars. Percentiles are interpolated over the awarded amounts."}</p>
<p class="note">{t['note_scope']}</p>
<p class="note">{t['note_method']}</p>
<p class="note">{t['note_dedupe']}</p>
<p class="note">{t['note_missing']}</p>
{('<p class="note">' + t['thin'] + '</p><ul>' + thin_html + '</ul>') if thin else ''}
{t['how']}
<p class="note">{t['cta']}</p>
<p><a href="{raw_name}">{t['raw']}</a> · <a href="mailto:support@olcontrol.com">{t['contact']}</a></p>
<p><a href="{home}">← {t['back']}</a></p>
</main>
<footer class="site"><div class="wrap"><p class="copy">© 2026 OL — Optimization and Logistics.
{"Données SEAO, licence CC BY 4.0. Classement par titre de contrat." if lang=='fr' else "SEAO data, CC BY 4.0 licence. Classification by contract title."}
<span id="build">BUILDSTAMP</span></p></div></footer>
</body>
</html>
"""
    return doc, raw_name


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", required=True)
    ap.add_argument("--out-dir", default=str(REPO))
    args = ap.parse_args()
    model = build(args.cache, "")
    end = model["weeks_covered"][1]
    out = Path(args.out_dir)
    jpath = out / "tools" / "carnet" / f"qc-component-benchmark-{end}.json"
    jpath.parent.mkdir(parents=True, exist_ok=True)
    jpath.write_text(json.dumps(model, ensure_ascii=False, indent=1, sort_keys=False))
    for lang, rel in (("fr", "carnet.html"), ("en", "en/carnet.html")):
        doc, raw_name = render(model, lang)
        p = out / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(doc)
    pub = sum(1 for c in model["components"] if c["published"])
    print(f"works awards {model['works_awards']}, priced {model['works_with_value']}")
    print(f"component awards {model['component_awards']}, priced {model['component_awards_with_value']}")
    print(f"components published {pub} / {len(model['components'])} (min sample {MIN_SAMPLE})")
    for c in model["components"]:
        print(f"  {c['key']:12s} n={c['n_valued']:4d} "
              f"median={c.get('median')} p25={c.get('p25')} p75={c.get('p75')}"
              f"{'' if c['published'] else '  (thin)'}")
    print("wrote", jpath)


if __name__ == "__main__":
    main()
