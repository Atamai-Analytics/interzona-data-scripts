"""Zinc build-out (14 Dec 2026, from report_spec_build_TEMPLATE.py): build zinc_report_spec_20261214.json from helper extractions out_A..D.json
(12 user-approved files in D:/CriticalMineralsDB/Documents/RAG/Ingest/zinc_20261214, source URLs in _source_urls.txt there).
Rows ONE PER COMMODITY (Zn, Pb, Ag, Cu, Au, Ge) for the same tonnage; ZnEq only in comments. The MMG statement gives two documents (Dugald River,
Rosebery). Producing operations' period figures go into the document text, never into fs_ facts. Project notes: the helpers' project_notes +
NOTES below; report_load.py writes them to core.project_notes.
"""

import json, re
from project_notes_lib import check_notes
# ---- EDIT: paths, commodity ids, assignments, new companies / occurrences, notes ----
SP = "C:/Users/dean/AppData/Local/Temp/claude/s/115530879137/scratchpad/zn/"
OUT = "C:/Users/dean/claude_lithosurfer/lithosurfer-work/gold_schema/zinc_report_spec_20261214.json"
objs = {(o["file"] + ("#Rosebery" if "rosebery" in (o.get("project") or "").lower() else "")): o for L in "ABCD" for o in json.load(open(SP + f"out_{L}.json", encoding="utf-8"))}
ZN, PB, AG, CU, AU, GE, IN, MN = 1109, 1108, 1115, 1106, 1116, 1145, 1087, None
CLS = {"Proved": "Proven", "Proven": "Proven", "Proved+Probable": "Proven+Probable", "Total": "Measured+Indicated+Inferred"}
AGG = {"Measured+Indicated", "Total", "Proved+Probable"}
D, P = "DEVELOPMENT", "PRODUCER"
ASSIGN = {   # file (#Rosebery for the second MMG object): (occurrence, project, company, new project name, status, primary commodity)
 "Hermosa_FID_ASX_20240215.pdf": (337099, 85, 21, None, None, ZN),
 "Hermosa_ProjectUpdate_ASX_20260430.pdf": (337099, 85, 21, None, None, ZN),
 "KudzZeKayah_FS_ASX_20261102.pdf": (611598, 3530, 611, None, None, ZN),
 "TalaHamza_MiningStudy_ASX_20260330.pdf": (1200105, "NEW", "NEW:terramin", "Tala Hamza Zinc Project (Terramin / WMZ JV, Algeria)", D, ZN),
 "Prieska_DFS_ASX_20250328.pdf": (370587, "NEW", "NEW:orion", "Prieska Copper Zinc Mine (Orion Minerals, Northern Cape)", D, ZN),
 "Kipushi_FS_NI43101_20220303.pdf": (426565, "NEW", 694, "Kipushi Zinc Mine (Ivanhoe Mines / Gecamines, DRC)", P, ZN),
 "BunkerHill_TRS_SK1300_20230414.htm": (401683, "NEW", "NEW:bunkerhill", "Bunker Hill Mine restart (Bunker Hill Mining, Idaho)", P, ZN),
 "DugaldRiver_MMG_MROR_20260630.pdf": (1094881, "NEW", 625, "Dugald River Zinc Mine (MMG, Queensland)", P, ZN),
 "DugaldRiver_MMG_MROR_20260630.pdf#Rosebery": (1096114, "NEW", 625, "Rosebery Zinc-Lead Mine (MMG, Tasmania)", P, ZN),
 "Tara_Boliden_MRMR_20251231.pdf": (487968, "NEW", 708, "Tara Zinc Mine (Boliden, Navan, Ireland)", P, ZN),
 "RedDog_Teck_AIF_2025.pdf": (304921, "NEW", 602, "Red Dog Zinc Mine (Teck, Alaska)", P, ZN),
 "Aripuana_Nexa_YE2025_Reserves_20260326.pdf": (1276056, "NEW", "NEW:nexa", "Aripuana Zinc Mine (Nexa Resources, Mato Grosso)", P, ZN),
 "Aripuana_Nexa_TRS_20210115.htm": (1276056, "SAME:Aripuana_Nexa_YE2025_Reserves_20260326.pdf", "NEW:nexa", None, None, ZN),
}
DEPOCC = []
SKIP = set()
SUPERSEDED = {"Hermosa_FID_ASX_20240215.pdf", "Aripuana_Nexa_TRS_20210115.htm"}   # resources/reserves replaced by the Apr 2026 Hermosa update / Nexa YE2025 statement; facts kept
RESONLY = set()
TAXLESS = set()
DROPDEP = re.compile(r"(?i)bodies total|^total\b")   # Kipushi zinc-rich / copper-rich body totals repeat the deposit rows
NOTES = {   # file: [{"kind", "note"}] added to the helper's project_notes
 "TalaHamza_MiningStudy_ASX_20260330.pdf": [{"kind": "caution", "note": "On 29 October 2026 Terramin said it is reviewing its options for Tala Hamza; check the project's current status before describing it as advancing."}],
 "KudzZeKayah_FS_ASX_20261102.pdf": [{"kind": "study_status", "note": "BMC signed a zinc concentrate sales agreement with Teck on 10 December 2026, after the updated feasibility study."}],
 "Prieska_DFS_ASX_20250328.pdf": [{"kind": "study_status", "note": "Orion announced funding arrangements with Glencore on 19 October 2026, after DFS-25; the 'not yet financed' position in the DFS may be out of date."}],
 "Kipushi_FS_NI4301_20220303.pdf".replace("4301", "43101"): [{"kind": "study_status", "note": "Kipushi has been producing zinc concentrate since 2024; the 2022 feasibility study is still the latest technical report, so its economics are pre-production estimates, not operating results."}],
 "BunkerHill_TRS_SK1300_20230414.htm": [{"kind": "study_status", "note": "Bunker Hill Mining reported first concentrate production in June 2026; the 2023 PFS has not been updated, so its economics pre-date the restart."}],
 "Aripuana_Nexa_YE2025_Reserves_20260326.pdf": [{"kind": "ownership", "note": "Votorantim agreed on 27 August 2026 to sell its controlling stake in Nexa Resources to Boliden (Nexa press release); check the deal status before stating current ownership."}],
}
NEW_COMPANIES = {"terramin": ("Terramin Australia Ltd", "TZN", "ASX", ZN), "orion": ("Orion Minerals Ltd", "ORN", "ASX/JSE", ZN),
                 "bunkerhill": ("Bunker Hill Mining Corp.", "BNKR", "TSXV", ZN), "nexa": ("Nexa Resources S.A.", "NEXA", "NYSE/TSX", ZN)}
NEW_OCC = {}
TOTAL = re.compile(r"^\s*(project |grand |overall )?total\b|consolidated|all deposits|all areas|^project$|whole project", re.I)

def key(r):
    return ((r.get("deposit") or "").lower(), (r.get("material") or "").lower())


out = []
for f, o in objs.items():
    if f in SKIP: continue
    occ, prj, comp, pname, pstat, pcom = ASSIGN[f]
    res = [] if f in SUPERSEDED else o["resources"]
    if f in RESONLY: res = [r for r in res if r["class"] in ("Proved", "Proven", "Probable", "Proved+Probable")]   # superseded/duplicated by the companion file   # its reserve rows repeat the companion Ore Reserve release (file b)
    if f.startswith("BunkerHill"):   # stated reserve = diluted Total Plan; deposit rows are undiluted subtotals; Total Plan contained figures are inconsistent (about half tonnage x grade)
        res = [dict(r, contained={}, note=(r.get("note") or "") + " Contained metal not recorded: the report's Total Plan contained figures do not match tonnage x grade.") if r["class"] == "Probable" and not r.get("deposit") else r
               for r in res if not (r["class"] == "Probable" and r.get("deposit"))]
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
        if cls == "Proved+Probable" and {"Proved", "Probable"} <= {x["class"] for x in res} | ({"Proved"} if any(x["class"] == "Proven" for x in res) else set()): continue   # P+P beside separate Proven/Probable rows
        if cls in AGG and any(x["class"] not in AGG and isres(x) == isres(r) and (x.get("deposit") or "").lower() == (r.get("deposit") or "").lower() for x in res): continue   # aggregate of class rows (material label may differ)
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
        if g.get("Zn_pct") is not None: specs.append((ZN, g["Zn_pct"], "% Zn", [("Zn_kt", "kt Zn"), ("Zn_t", "t Zn"), ("Zn_Mlb", "Mlb Zn")]))
        if g.get("Pb_pct") is not None: specs.append((PB, g["Pb_pct"], "% Pb", [("Pb_kt", "kt Pb"), ("Pb_t", "t Pb"), ("Pb_Mlb", "Mlb Pb")]))
        if g.get("Ag_gpt") is not None: specs.append((AG, g["Ag_gpt"], "g/t Ag", [("Ag_Moz", "Moz Ag"), ("Ag_koz", "koz Ag")]))
        if g.get("Cu_pct") is not None: specs.append((CU, g["Cu_pct"], "% Cu", [("Cu_kt", "kt Cu"), ("Cu_t", "t Cu"), ("Cu_Mlb", "Mlb Cu")]))
        if g.get("Au_gpt") is not None: specs.append((AU, g["Au_gpt"], "g/t Au", [("Au_koz", "koz Au")]))
        if g.get("Ge_ppm") is not None: specs.append((GE, g["Ge_ppm"], "ppm Ge", [("Ge_t", "t Ge")]))
        specs = [x for x in specs if not (x[0] != ZN and not x[1] and not any(ct.get(k) for k, _ in x[3]))] or specs   # drop zero-grade co-product rows
        if not specs: specs.append((ZN, None, None, [("Zn_kt", "kt Zn"), ("Zn_t", "t Zn"), ("Zn_Mlb", "Mlb Zn")]))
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
        if x["type"] == "fs_sustaining_capex" and "/t" in u: continue
        if f == "Hermosa_FID_ASX_20240215.pdf" and x["type"] == "fs_c1_cost": continue   # South32 "operating unit cost", not C1 (kept in the text)   # a per-tonne sustaining cost is not a capital figure
        if re.fullmatch(r"(A|US|C)\$B|EUR B", u): v, u = round(v * 1000, 1), u[:-1] + "M"; x = dict(x, text=x["text"] + " (stated in billions)")
        if x["type"] == "fs_payback" and "month" in u: v, u = round(v / 12, 2), "years"; x["text"] += " (stated in months)"
        if f in TAXLESS and x["type"].startswith(("fs_npv_posttax", "fs_irr_posttax")):
            x = dict(x, type=x["type"].replace("_posttax", ""), text=x["text"] + " (tax basis not stated in the release)")
        facts.append({"type": x["type"], "value": v, "unit": u[:30], "text": x["text"]})
    out.append({"file": f.split("#")[0], "key": f, "project": o["project"], "company": o["company"], "title": o["title"], "dtype": o["document_type"][:50], "pdate": o["pdate"],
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
