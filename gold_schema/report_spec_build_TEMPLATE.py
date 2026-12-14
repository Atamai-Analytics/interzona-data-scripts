"""Build-out spec builder TEMPLATE (from 14 Dec 2026; copy to <x>_report_spec_build_<date>.py and edit the EDIT blocks - the values below are
the tin build-out's, as an example). Reads the helpers' out_*.json (written to BRIEF_buildout_TEMPLATE.md), writes <x>_report_spec_<date>.json for
report_load.py (--spec ... --root ... --tag claude_report_summaries_<x>_<date> --date "<d Mon yyyy>").
PROJECT NOTES: each spec document carries "notes" = the helper's "project_notes" for that file + NOTES[file] below (your own review of study
status, basis, price case, superseded studies, ownership, cautions). report_load.py writes them to core.project_notes for the document's project.
Do NOT write per-project paragraphs in the app note; add only general rules for a new commodity (units, commodity ids, how to read rows).
Tin-specific rules kept as the example: % Sn grades with co-product rows where stated; rows without an in-situ grade keep tonnage with grade NULL;
deposit rows to their own occurrences; producing operations' period figures go into the document text, never into fs_ facts.
"""

import json, re
from project_notes_lib import check_notes
# ---- EDIT: paths, commodity ids, assignments, new companies / occurrences, notes ----
SP = "C:/Users/dean/AppData/Local/Temp/claude/s/115530879137/scratchpad/sn/"
OUT = "C:/Users/dean/AppData/Local/Temp/claude/s/115530879137/scratchpad/pn/TEMPLATE_test_spec.json"   # EDIT: gold_schema/<x>_report_spec_<date>.json
objs = {o["file"]: o for L in "ABCDEF" for o in json.load(open(SP + f"out_{L}.json", encoding="utf-8"))}
SN, W, CU, ZN, AG, IN = 1097, 1103, 1106, 1109, 1115, 1087
CLS = {"Proved": "Proven", "Proven": "Proven", "Proved+Probable": "Proven+Probable", "Total": "Measured+Indicated+Inferred"}
AGG = {"Measured+Indicated", "Total", "Proved+Probable"}
D, P = "DEVELOPMENT", "PRODUCER"
ASSIGN = {   # file: (occurrence, project, company, new project name, status, primary commodity)
 "Bisie_TR_NI43101_20220422.pdf": ("NEW:bisie", "NEW", "NEW:alphamin", "Bisie Tin Mine - Mpama North + Mpama South (Alphamin, DRC)", P, SN),
 "Bisie_MDA_Q3_2026.pdf": ("NEW:bisie", "SAME:Bisie_TR_NI43101_20220422.pdf", "NEW:alphamin", None, None, SN),
 "Renison_MRE_ASX_20260629.pdf": (1095221, "NEW", "NEW:metalsx", "Renison Tin Operation (Tasmania Tin JV, Metals X 50%)", P, SN),
 "Renison_OreReserve_ASX_20261208.txt": (1095221, "SAME:Renison_MRE_ASX_20260629.pdf", "NEW:metalsx", None, None, SN),
 "SouthCrofty_PEA_NI43101_20250929.pdf": (508452, "NEW", "NEW:cornish", "South Crofty Tin Project (Cornish Metals, Cornwall)", D, SN),
 "Redmoor_Sensitivity_RNS_20260326.pdf": (467414, "NEW", "NEW:strategic", "Redmoor Tin-Tungsten-Copper Project (Strategic Minerals, Cornwall)", D, SN),
 "EastKemptville_PEA_NI43101_20180830.pdf": (611467, 3279, 465, None, None, SN),
 "Taronga_DFS_20240502.pdf": (1096023, "NEW", "NEW:firsttin", "Taronga Tin Project (First Tin, New South Wales)", D, SN),
 "Oropesa_DFS_ASX_20250404.pdf": ("NEW:oropesa", "NEW", "NEW:elementos", "Oropesa Tin Project (Elementos, Cordoba, Spain)", D, SN),
 "Tallebung_PFS_ASX_20260810.pdf": (1095801, 755, 328, None, None, SN),
 "Heemskirk_Scoping_ASX_20240902.pdf": (1094875, "NEW", "NEW:stellar", "Heemskirk Tin Project - Queen Hill, Severn, Montana (Stellar Resources, Tasmania)", D, SN),
 "Heemskirk_QueenHill_MRE_ASX_20260223.pdf": (1094875, "SAME:Heemskirk_Scoping_ASX_20240902.pdf", "NEW:stellar", None, None, SN),
 "Heemskirk_Severn_MRE_ASX_20260702.pdf": (1094875, "SAME:Heemskirk_Scoping_ASX_20240902.pdf", "NEW:stellar", None, None, SN),
 "Uis_AnnualReport_FY2026.pdf": (1197863, "NEW", "NEW:andrada", "Uis Tin Mine (Andrada Mining, Namibia)", P, SN),
 "Timah_AnnualReport_2025.pdf": (322471, "NEW", "NEW:timah", "PT Timah tin operations - Bangka Belitung (Indonesia)", P, SN),
 "Minsur_4Q25_Results.pdf": (1228375, "NEW", "NEW:minsur", "San Rafael Tin Mine (Minsur, Peru)", P, SN),
}
DEPOCC = [(re.compile(r"(?i)queen hill"), 1125936), (re.compile(r"(?i)severn"), 1095681), (re.compile(r"(?i)pitinga"), 576512)]   # deposit rows -> their own occurrence
SKIP = set()
SUPERSEDED = {"Heemskirk_Scoping_ASX_20240902.pdf", "Heemskirk_QueenHill_MRE_ASX_20260223.pdf", "Uis_AnnualReport_FY2026.pdf"}   # Uis: only an unclassified "135 Mt" mention, no table; Heemskirk: the Jul 2026 Severn release tabulates the current project resource; facts kept
RESONLY = {"Renison_OreReserve_ASX_20261208.txt"}   # its resource table repeats the Jun 2026 MRE release
TAXLESS = set()
DROPDEP = re.compile(r"(?i)maiden MRE")   # Bisie: superseded Feb 2022 Mpama South maiden estimate
CUROW = {"Oropesa_DFS_ASX_20250404.pdf", "Redmoor_Sensitivity_RNS_20260326.pdf", "Tallebung_PFS_ASX_20260810.pdf"}   # files whose Cu/Zn/Ag carry real value as co-products
NOTES = {   # file: [{"kind": one of project_notes_lib.KINDS, "note": "..."}] - added to the helper's project_notes for that file
 "Oropesa_DFS_ASX_20250404.pdf": [{"kind": "price_case", "note": "Base case US$30,000/t Sn."}],
}
NEW_COMPANIES = {"alphamin": ("Alphamin Resources Corp.", "AFM", "TSXV", SN), "metalsx": ("Metals X Ltd", "MLX", "ASX", SN),
                 "cornish": ("Cornish Metals Inc.", "CUSN", "AIM/TSXV", SN), "strategic": ("Strategic Minerals plc", "SML", "AIM", SN),
                 "firsttin": ("First Tin plc", "1SN", "LSE", SN), "elementos": ("Elementos Ltd", "ELT", "ASX", SN),
                 "stellar": ("Stellar Resources Ltd", "SRZ", "ASX", SN), "andrada": ("Andrada Mining Ltd", "ATM", "AIM", SN),
                 "timah": ("PT Timah Tbk", "TINS", "IDX", SN), "minsur": ("Minsur S.A.", "MINSURI1", "BVL", SN)}
NEW_OCC = {"bisie": ("Bisie tin deposits - Mpama North and Mpama South, Walikale, North Kivu", -1.06, 27.71, "REGIONAL", "Congo, Democratic Republic of the",
                     "centre of exploitation permit PE13155 (27 39-27 46.5 E, 1 00-1 07 S, TR Table 4.1) - approximate", SN),
           "oropesa": ("Oropesa tin deposit, Fuente Obejuna, Cordoba", 38.27, -5.42, "TOWN_CENTROID", "Spain",
                       "municipality of Fuente Obejuna, about 75 km NW of Cordoba (DFS 11.2) - town position, approximate", SN)}
TOTAL = re.compile(r"^\s*(project |grand |overall )?total\b|consolidated|all deposits|all areas|^project$|whole project", re.I)

def key(r):
    return ((r.get("deposit") or "").lower(), (r.get("material") or "").lower())


out = []
for f, o in objs.items():
    if f in SKIP: continue
    occ, prj, comp, pname, pstat, pcom = ASSIGN[f]
    res = [] if f in SUPERSEDED else o["resources"]
    if f in RESONLY: res = [r for r in res if r["class"] in ("Proved", "Proven", "Probable", "Proved+Probable")]   # superseded/duplicated by the companion file   # its reserve rows repeat the companion Ore Reserve release (file b)
    has_cls = {(key(r), r["class"] in ("Proved", "Probable")) for r in res if r["class"] not in AGG}
    rows = []
    PERIOD = re.compile(r"(?i)\byears?\b|wellfield")   # time-period / wellfield labels are not a deposit breakdown
    def isres(r): return r["class"] in ("Proved", "Proven", "Probable", "Proved+Probable")
    def realdep(r): return not re.search(r"(?i)subset of|\(part of the", r.get("note") or "") and r.get("deposit") and not TOTAL.search(r["deposit"]) and not PERIOD.search(r["deposit"])
    has_dep = {r["class"]: True for r in res if realdep(r)}   # per class: drop a total only where that class has deposit rows
    notes = [(r.get("note") or "") for r in res]
    both = any(re.search(r"(?i)inclusive", n) for n in notes) and any(re.search(r"(?i)exclusive", n) for n in notes)
    for r in res:
        cls = r["class"]
        n0 = r.get("note") or ""
        if re.search(r"(?i)subset of|\(part of the|\bsubset\b", n0): continue
        if DROPDEP.search(r.get("deposit") or ""): continue          # a subset row repeats part of another row
        if both and re.search(r"(?i)exclusive", n0) and not re.search(r"(?i)inclusive", n0): continue   # keep the inclusive table only
        if cls in AGG and not realdep(r) and any(x["class"] not in AGG and isres(x) == isres(r) for x in res): continue   # aggregate total of class rows
        if not r.get("material") and r.get("deposit") and any(x is not r and x["class"] == cls and x.get("deposit") == r["deposit"] and x.get("material") for x in res): continue   # deposit total of material-split rows
        if has_dep.get(cls) and not realdep(r) and not (r.get("deposit") and PERIOD.search(r["deposit"])): continue   # project totals duplicate the deposit rows
        if cls in AGG and (key(r), cls == "Proved+Probable") in has_cls:
            continue                                   # aggregate already covered by class rows
        t, tu = r.get("Mt"), "Mt"
        if t is None and r.get("Mst") is not None: t, tu = r["Mst"], "M short tons"
        if t is None: tu = None
        g, ct = r.get("grades") or {}, r.get("contained") or {}
        extra = []
        base = "; ".join(x for x in [r.get("deposit"), r.get("material"), (f"cut-off {r['cutoff']}" if r.get("cutoff") else None)] if x)
        note = (base + ": " if base else "") + (r.get("note") or "") + (" [" + ", ".join(extra) + "]" if extra else "") + f" (p{r.get('page')})"
        row_occ = next((oc for rx, oc in DEPOCC if rx.search(r.get('deposit') or '')), None)
        specs = []
        if g.get("Sn_pct") is not None: specs.append((SN, g["Sn_pct"], "% Sn", [("Sn_kt", "kt Sn"), ("Sn_t", "t Sn")]))
        if g.get("WO3_pct") is not None: specs.append((W, g["WO3_pct"], "% WO3", [("WO3_kt", "kt WO3"), ("WO3_t", "t WO3"), ("WO3_mtu", "mtu WO3")]))
        if g.get("Cu_pct") is not None and f in CUROW: specs.append((CU, g["Cu_pct"], "% Cu", [("Cu_kt", "kt Cu"), ("Cu_t", "t Cu")]))
        if g.get("Zn_pct") is not None and f in CUROW: specs.append((ZN, g["Zn_pct"], "% Zn", [("Zn_kt", "kt Zn"), ("Zn_t", "t Zn")]))
        if g.get("Ag_gpt") is not None and f in CUROW: specs.append((AG, g["Ag_gpt"], "g/t Ag", [("Ag_Moz", "Moz Ag"), ("Ag_koz", "koz Ag")]))
        specs = [x for x in specs if not (x[0] != SN and not x[1] and not any(ct.get(k) for k, _ in x[3]))] or specs   # drop zero-grade co-product rows
        if not specs: specs.append((pcom, None, None, [("Sn_kt", "kt Sn"), ("Sn_t", "t Sn")] if pcom == SN else []))   # PT Timah: tin tonnes only
        used = {x[2] for x in specs if x[2]}
        ex = [f"{k} {v}" for k, v in g.items() if v is not None and not any(k.split("_")[0] in u for u in used)]
        ex += [f"{k} {v}" for k, v in ct.items() if v is not None and not any(k.split("_")[0] in u for u in used)]
        note2 = (note[:-len(f" (p{r.get('page')})")] + (" [" + ", ".join(ex) + "]" if ex else "") + ("" if specs[0][1] is not None else " [no in-situ grade stated]") + f" (p{r.get('page')})").strip()
        for cid, gv, gu, cks in specs:
            cont, cu = None, None
            for ck, cun in cks:
                if ct.get(ck) not in (None, 0, 0.0): cont, cu = ct[ck], cun; break
            rows.append({"commodity_id": cid, "class": CLS.get(cls, cls), "standard": (r.get("standard") or "")[:30], "eff": r.get("effective_date") or o.get("effective_date"),
                         "t": t, "tu": tu, "grade": gv, "gu": gu, "cont": cont, "cu": cu, "note": note2[:1000], "occ": row_occ})
    facts = []
    for x in o["facts"]:
        v, u = x["value"], x["unit"]
        if v is None: continue
        if x["type"] == "fs_sustaining_capex" and "/t" in u: continue   # Bisie: per-tonne sustaining cost, not a capital figure
        if f.startswith(("Renison_MRE", "Uis_")): continue   # resource cut-off price / impairment-model assumptions, not study economics (kept in the text)
        if re.fullmatch(r"(A|US|C)\$B|EUR B", u): v, u = round(v * 1000, 1), u[:-1] + "M"; x = dict(x, text=x["text"] + " (stated in billions)")
        if x["type"] == "fs_payback" and "month" in u: v, u = round(v / 12, 2), "years"; x["text"] += " (stated in months)"
        if f in TAXLESS and x["type"].startswith(("fs_npv_posttax", "fs_irr_posttax")):
            x = dict(x, type=x["type"].replace("_posttax", ""), text=x["text"] + " (tax basis not stated in the release)")
        facts.append({"type": x["type"], "value": v, "unit": u[:30], "text": x["text"]})
    out.append({"file": f, "project": o["project"], "company": o["company"], "title": o["title"], "dtype": o["document_type"][:50], "pdate": o["pdate"],
                "pages": o.get("pages"), "char_ranges": o.get("char_ranges"), "occ": occ, "prj": prj, "comp": comp, "pname": pname, "pstat": pstat, "pcom": pcom, "rows": rows, "facts": facts,
                "flags": o.get("flags", []), "operating": o.get("operating", []),
                "notes": (o.get("project_notes") or []) + NOTES.get(f, [])})
    check_notes(out[-1]["notes"], f)
for o in out:
    for r in o["rows"]:
        for k, n in (("gu", 20), ("cu", 20), ("class", 30), ("standard", 30), ("tu", 20)):
            assert len(r[k] or "") <= n, (o["file"], k, r[k])
out.sort(key=lambda o: str(o["prj"]).startswith("SAME:"))   # create each new project before files that attach to it
missing = set(ASSIGN) - set(objs); extra = set(objs) - set(ASSIGN) - SKIP; assert not extra, extra
json.dump({"companies": NEW_COMPANIES, "occurrences": NEW_OCC, "docs": out}, open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print("docs", len(out), "rows", sum(len(o["rows"]) for o in out), "facts", sum(len(o["facts"]) for o in out), "notes", sum(len(o["notes"]) for o in out), "MISSING", missing)
for o in out: print(f"{o['file'][:44]:44s} rows {len(o['rows']):3d} facts {len(o['facts']):3d} occ {o['occ']} prj {o['prj']}")
