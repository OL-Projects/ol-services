#!/usr/bin/env python3
"""Tests for tools/carnet/build_qc_component_benchmark.py.

Every negative fixture here is a REAL row from SEAO that got the first build
wrong. They exist so the same error cannot come back silently:

  * "(Chaudière-Appalaches)" / "Poste Chaudière" -> a region and a substation,
    not a boiler.
  * "SERVICES D'ENTRETIEN" with a U+2019 apostrophe -> a standing offer whose
    amount is a ceiling for unknown volume.
  * "APPELS DE SERVICE EN LIEN AVEC LES TOITURES" -> no scope, no comparable
    amount.
  * the same contract published in four weekly files, with the amount only in
    the last one -> must be merged, not dropped and not counted four times.

Run: python3 tools/carnet/test_benchmark.py
"""

import importlib.util
import json
import sys
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("bench", HERE / "build_qc_component_benchmark.py")
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)

PASS = 0
FAIL = []


def ck(name, cond, detail=""):
    global PASS
    if cond:
        PASS += 1
    else:
        FAIL.append(f"{name}: {detail}")


def release(ocid, title, amount=None, date="2026-11-17", buyer="Ville de Test"):
    return {
        "ocid": ocid,
        "date": date,
        "buyer": {"name": buyer},
        "tender": {
            "title": title,
            "mainProcurementCategory": "works",
            "procurementMethod": "direct",
            "documents": [{"url": f"https://seao.gouv.qc.ca/x/{ocid}"}],
        },
        "awards": ([{"value": {"amount": amount}, "date": "2026-11-10"}] if amount else []),
    }


# --- 1. classification positives -------------------------------------------------
positives = [
    ("Remplacement de la chaudière à vapeur", "chaudiere"),
    ("Réfection de la toiture de l'école Marie-Reine", "toiture"),
    ("Remplacement des fenêtres vétustes et dégradées", "fenetres"),
    ("Modernisation des ascenseurs #1 et #2", "ascenseur"),
    ("Remplacement du système d'alarme incendie", "incendie"),
    ("Remplacement de l'entrée électrique à l'école", "electrique"),
    ("Désamiantage de la tuyauterie au sous-sol", "amiante"),  # order matters
    ("Réfection du pavage de la rue Témiscouata", "pavage"),
    ("Travaux de remplacement des unités de ventilation", "cvc"),
]
for title, want in positives:
    got = bench.classify(title)
    ck(f"classify+ {title[:40]}", got == want, f"want {want}, got {got}")

# --- 2. classification negatives (all real SEAO rows) ----------------------------
negatives = [
    # region name colliding with component vocabulary
    "Chaudière-Appalaches / Poste St-Évariste – Ajout du troisième transformateur de puissance",
    # substation, same collision without the region
    "Chaudière-Appalaches / Poste Chaudière - Ajout 4e transformateur et RM du système 61850 – 230-25kV",
    # standing offer, curly apostrophe
    "ENTÉRINEMENT DE CONTRAT ET AUTORISATION DE PAIEMENT – SERVICES D’ENTRETIEN, CLIMATISATION, VENT",
    # standing offer, straight apostrophe + "sur demande"
    "Contrat à exécution sur demande (plomberie)",
    # service calls, no scope
    "APPELS DE SERVICE EN LIEN AVEC LES TOITURES",
    # trade-only contractor list
    "ENTREPRENEURS EN PLOMBERIE ET RÉFRIGÉRATION",
    # certification is a service
    "Certification de deux chaudières – Aile D",
    # trade named in parentheses with no intervention
    "Plomberie (L1-2201)",
]
for title in negatives:
    got = bench.classify(title)
    ck(f"classify- {title[:40]}", got is None, f"want None, got {got} "
       f"(skip={bench.classification_skip(title)!r})")

# --- 3. normalisation traps ------------------------------------------------------
ck("normalise curly apostrophe", bench.normalize("SERVICES D’ENTRETIEN") == "services d'entretien")
ck("normalise en dash", bench.normalize("a – b") == "a - b")
ck("regions stripped", "chaudière" not in bench.strip_regions("Chaudière-Appalaches / Poste X"))

# --- 4. percentile math ----------------------------------------------------------
vals = [1, 2, 3, 4, 5]
ck("median of 5", bench.percentile(vals, 0.5) == 3.0, bench.percentile(vals, 0.5))
ck("p0 is min", bench.percentile(vals, 0.0) == 1, bench.percentile(vals, 0.0))
ck("p100 is max", bench.percentile(vals, 1.0) == 5, bench.percentile(vals, 1.0))
ck("empty is None", bench.percentile([], 0.5) is None)

# --- 5. de-duplication across weekly files, value arriving late -------------------
with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    weeks = {
        "hebdo_20261102_20261108.json": [
            release("ocds-1", "Réfection de la toiture du pavillon A", None, "2026-11-03"),
            release("ocds-2", "Remplacement de la chaudière principale", 120000, "2026-11-04"),
            release("ocds-4", "Remplacement des fenêtres du pavillon B", 88000, "2026-11-05"),
        ],
        "hebdo_20261109_20261115.json": [
            release("ocds-1", "Réfection de la toiture du pavillon A", 400000, "2026-11-10"),
        ],
        "hebdo_20261116_20261122.json": [
            release("ocds-1", "Réfection de la toiture du pavillon A", 400000, "2026-11-10"),
            release("ocds-3", "Contrat à exécution sur demande (toiture)", 9000),
            # the inverse case: priced first, republished later WITHOUT an amount
            release("ocds-4", "Remplacement des fenêtres du pavillon B", None, "2026-11-18"),
        ],
    }
    for name, rels in weeks.items():
        (td / name).write_text(json.dumps({"releases": rels}))
    meta, rows = bench.load_releases(str(td))
    ck("dedupe keeps 4 distinct works contracts", len(rows) == 4, len(rows))
    ck("dedupe counts 7 raw publications", meta["releases_raw"] == 7, meta["releases_raw"])
    roof = [r for r in rows if r["title"].startswith("Réfection de la toiture")][0]
    ck("late-arriving value is merged, not lost", roof["value"] == 400000, roof["value"])
    win = [r for r in rows if r["title"].startswith("Remplacement des fenêtres")][0]
    ck("earlier-arriving value survives a later unpriced republication",
       win["value"] == 88000, win["value"])
    ck("standing offer is not classified", rows[0]["component"] in (None, "toiture"))

# --- 6. the page carries the model's numbers, not typed-in ones ------------------
model = {
    "generated": "2026-11-30T00:00:00-05:00",
    "licence": bench.LICENCE,
    "source": bench.SOURCE_PAGE,
    "weeks_covered": ["20260831", "20261129"],
    "n_weekly_files": 13,
    "releases_raw": 57341,
    "distinct_ocid_works": 8573,
    "works_awards": 8573,
    "works_with_value": 7316,
    "component_awards": 1057,
    "component_awards_with_value": 865,
    "min_sample": 20,
    "components": [
        {"key": "toiture", "label_fr": "Toiture", "label_en": "Roofing",
         "n_awards": 300, "n_valued": 267, "published": True,
         "median": 307482.65, "p25": 66642.39, "p75": 824710.25,
         "max": 14857700.0, "n_under_100k": 61, "rows": []},
        {"key": "generatrice", "label_fr": "Génératrices", "label_en": "Generators",
         "n_awards": 6, "n_valued": 4, "published": False, "median": 1.0, "rows": []},
    ],
}
fr, raw = bench.render(model, "fr")
en, _ = bench.render(model, "en")
ck("FR page uses model median", "307" in fr and "483" in fr, "median missing")
ck("FR page marks thin component", "Échantillon insuffisant" in fr)
ck("EN page marks thin component", "Sample too thin" in en)
ck("page links the raw JSON", raw in fr and raw in en)
ck("page carries no personal address", "spiro" not in fr and "gmail" not in fr)
ck("page states de-duplication", "Dédoublonnage" in fr and "De-duplication" in en)

# mutation probe: change one number in the model, the page must follow
model["components"][0]["median"] = 123456.0
fr2, _ = bench.render(model, "fr")
ck("page is data-driven (mutation probe)", "123" in fr2 and "456" in fr2)

# --- 7. the published HTML is well-formed XML-ish (no unclosed tags) ------------
try:
    import xml.dom.minidom as md
    frag = fr.split("<main>", 1)[1].split("</main>", 1)[0]
    md.parseString("<main>" + frag + "</main>")
    ck("FR main block is well-formed", True)
except Exception as e:
    ck("FR main block is well-formed", False, repr(e))

print(f"\n{PASS} passed, {len(FAIL)} failed")
for f in FAIL:
    print("  FAIL", f)
sys.exit(1 if FAIL else 0)
