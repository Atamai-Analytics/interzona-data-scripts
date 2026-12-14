"""Cleaned page texts (rag_ocr cache format) for the two AI-assisted rare-earth syntheses dropped in RAG/Ingest on 13 Dec 2026:
LREE_DeepDive.pdf and HREE_DeepDive.pdf, each with its GeoScienceWorld reference list (..._DeepDiveReferences.pdf) appended as the last pages.
Same treatment as docs 444/449/450 (rag_build_region_deep_dives.py): an ABOUT THIS DOCUMENT note on page 1 and inline [Atamai note: ...] flags.

Usage: python rag_build_ree_deep_dives.py <cache folder>   -> writes ocr_lree_deep_dive_20261213.json and ocr_hree_deep_dive_20261213.json
"""
import json, os, re, sys, unicodedata, pymupdf

D = "D:/CriticalMineralsDB/Documents/RAG/Ingest/"
OUT = sys.argv[1]
COMMON = ("Not a primary source: citation markers were lost in export, so claims cannot be traced to a single paper - cite the underlying "
          "papers (reference list at the end). Deposit figures are as reported in the literature, from different dates and standards, and "
          "mostly NOT code-compliant resources; for current resources prefer the database (resource tables and company reports). Definitions "
          "differ between the two notes: the LREE note counts Sm, Eu and Gd as light, the HREE note counts Gd as heavy.")
DOCS = {
    "lree_deep_dive_20261213": {
        "main": "LREE_DeepDive.pdf", "refs": "LREE_DeepDiveReferences.pdf",
        "note": ("ABOUT THIS DOCUMENT (added by Atamai Analytics when loading, 13 Dec 2026): internal synthesis on light rare earth element "
                 "deposits (minerals, deposit types, processing, production) compiled with an AI research assistant from GeoScienceWorld "
                 "papers. " + COMMON + " Flags: the Mt Weld and Bear Lodge figures are older than the database's; the 2020 production "
                 "figures are USGS figures for 2019.\n\n"),
        "inline": [
            ("favored over monazite due to its thorium-free nature",
             "favored over monazite due to its thorium-free nature [Atamai note: bastnasite is LOW in thorium, not free of it]"),
            ("7.9% TREO", "7.9% TREO [Atamai note: an older figure; the database holds Lynas's current Mt Weld resource and reserve]"),
            ("3.05% TREO", "3.05% TREO [Atamai note: differs from the resource in the database (2014: Measured+Indicated about 6.0 Mt at 4.1% TREO plus Inferred) - different date or cut-off; check before use]"),
            ("~4.91 million tons", "~4.91 million tons [Atamai note: basis unclear - an ore tonnage reported in the literature, not a code-compliant resource]"),
            ("(~22.3%)", "(~22.3%) [Atamai note: share not verified]"),
            ("As of 2020, China produced", "[Atamai note: the figures in this sentence are USGS production figures for 2019, not 2020 - use the database's production tables for current years] As of 2020, China produced"),
        ],
    },
    "hree_deep_dive_20261213": {
        "main": "HREE_DeepDive.pdf", "refs": "HREE_DeepDiveReferences.pdf",
        "note": ("ABOUT THIS DOCUMENT (added by Atamai Analytics when loading, 13 Dec 2026): internal synthesis on heavy rare earth element "
                 "deposits (ion-adsorption clays, alkaline-silicate, carbonatite, peralkaline granite, placer, deep-sea mud and other sources, "
                 "minerals, processing) compiled with an AI research assistant from GeoScienceWorld papers. " + COMMON + " Flags: the "
                 "alkaline-silicate table was cut off in export (notes column truncated) and its Nechalacho and Kvanefjeld figures are older "
                 "than the database's; Browns Range is not a placer deposit; the '1% of reserves' figure is not verified.\n\n"),
        "inline": [
            ("about 1% of global total rare earth", "about 1% [Atamai note: figure not verified] of global total rare earth"),
            ("160 Mt / 1.3%; eudialyte cum", "160 Mt / 1.3%; eudialyte cum[ulates - text cut off in export] [Atamai note: older figure; the database holds the current Nechalacho resource]"),
            ("278 Mt / 0.93%; agpaitic pegm", "278 Mt / 0.93%; agpaitic pegm[atite - text cut off in export]"),
            ("956 Mt / 1.08%; agpaitic neph", "956 Mt / 1.08%; agpaitic neph[eline syenite - text cut off in export] [Atamai note: older figure; the database holds the current Kvanefjeld resource (about 1 Bt)]"),
            ("Browns Range Dome, Western Australia:", "Browns Range Dome, Western Australia [Atamai note: NOT a placer - hydrothermal xenotime in metasediments; the reserve figure here is older, the database holds Northern Minerals' current Browns Range resource and reserve]:"),
            ("Canada (Douglass River)", "Canada (Douglas River, Athabasca Basin, Saskatchewan)"),
            ("This analysis draws on sources", "This analysis draws on sources (citation markers were lost in export - see the REFERENCES section below)"),
        ],
    },
}


def clean(t):
    t = t.replace("\u01af", "ff")
    t = unicodedata.normalize("NFKC", t)
    t = re.sub(r"[\u3000-\u9fff\uac00-\ud7af\ue000-\uf8ff\U0001F000-\U0001FFFF\u2600-\u27bf\ufe0f]", "", t)
    t = t.replace("\u2039", "").replace("\u203a", "")
    t = re.sub(r"[ \t]+\.(?=\s|$)", ".", t)
    t = re.sub(r"[ \t]+,", ",", t)
    t = re.sub(r"[ \t]+:(?=\s|$)", ":", t)
    t = re.sub(r"\n\s*\n\s*\n+", "\n\n", t)
    return t.strip()


for name, spec in DOCS.items():
    pages = {}
    d = pymupdf.open(D + spec["main"])
    for i, p in enumerate(d):
        pages[str(i + 1)] = clean(p.get_text())
    pages = {k: v.replace("Norra Kaar", "Norra Karr").replace("Mianning-Denchang", "Mianning-Dechang") for k, v in pages.items()}   # spelling fixes, all occurrences
    pages["1"] = spec["note"] + pages["1"]
    for old, new in spec["inline"]:
        hits = [k for k, v in pages.items() if old in v]
        if len(hits) != 1 or pages[hits[0]].count(old) != 1:
            sys.exit(f"{name}: inline target not found exactly once: {old!r} -> {hits}")
        pages[hits[0]] = pages[hits[0]].replace(old, new)
    r = pymupdf.open(D + spec["refs"])
    for i, p in enumerate(r):
        t = re.sub(r"\n?View full article\n?", "\n", clean(p.get_text()))
        pages[str(len(d) + 1 + i)] = ("REFERENCES (GeoScienceWorld article list behind the synthesis)\n" if i == 0 else "") + t
    json.dump(pages, open(os.path.join(OUT, f"ocr_{name}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    bad = sorted({c for v in pages.values() for c in v if ord(c) > 0x2FFF})
    print(name, "pages", len(pages), "main", len(d), "words", sum(len(v.split()) for v in pages.values()), "remaining high chars:", bad)
