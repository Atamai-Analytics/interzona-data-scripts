"""Manganese + vanadium + antimony build-out (13 Dec 2026): build mvs_report_spec_20261213.json from helper extractions out_P..W.json
(21 user-approved files in D:/CriticalMineralsDB/Documents/RAG/Ingest/mvs_20261213; SEC exhibits read via txt/<name>.txt).
Same rules as pgm_report_spec_build_20261213.py. Grades: % Mn (or % MnO where the report gives only MnO), % V2O5, % Sb with g/t Au for
gold-antimony deposits, % Fe for iron-only rows; rows without an in-situ grade keep tonnage with grade NULL.
"""
import json, re
SP = "C:/Users/dean/AppData/Local/Temp/claude/s/115530879137/scratchpad/mvs/"
OUT = "C:/Users/dean/claude_lithosurfer/lithosurfer-work/gold_schema/mvs_report_spec_20261213.json"
objs = {o["file"]: o for L in "PQRSTUVW" for o in json.load(open(SP + f"out_{L}.json", encoding="utf-8"))}
MN, V, SB, AU, FE = 1112, 1114, 1146, 1116, 1111
CLS = {"Proved": "Proven", "Proven": "Proven", "Proved+Probable": "Proven+Probable", "Total": "Measured+Indicated+Inferred"}
AGG = {"Measured+Indicated", "Total", "Proved+Probable"}
D, P, CM = "DEVELOPMENT", "PRODUCER", "CARE_AND_MAINTENANCE"
ASSIGN = {   # file: (occurrence, project, company, new project name, status, primary commodity)
 "KHill_DFS_NI43101_20260710.pdf": (305378, "NEW", "NEW:giyani", "K.Hill Manganese Project + HPMSM plant (Giyani Metals, Botswana)", D, MN),
 "BatteryHill_PFS_FactSheet_20261130.pdf": (611472, 3286, 472, None, None, MN),
 "BatteryHill_PEA_NI43101_20220624.pdf": (611472, 3286, 472, None, None, MN),
 "Butcherbird_FSupdate_ASX_20250122.pdf": (820543, 728, 304, None, None, MN),
 "LouisianaHPMSM_FS_ASX_20230412.pdf": ("NEW:louisiana", "NEW", 304, "Louisiana HPMSM Refinery (Element 25, USA)", D, MN),
 "Wandanya_Scoping_ASX_20261202.pdf": (810981, "NEW", "NEW:blackcanyon", "Wandanya Mn-Fe Project (Black Canyon, East Pilbara)", D, MN),
 "HunanHPMSM_FS_ASX_20240507.pdf": ("NEW:hunan", "NEW", "NEW:firebird", "Hunan HPMSM Plant, Jinshi (Firebird Metals, China)", D, MN),
 "Oakover_ScopingUpdate_ASX_20230830.pdf": ("NEW:oakover", "NEW", "NEW:firebird", "Oakover Manganese Project (Firebird Metals, East Pilbara)", D, MN),
 "Steelpoortdrift_DFS_ASX_20221004.pdf": (1200089, "NEW", "NEW:vr8", "Steelpoortdrift Vanadium Project (Vanadium Resources, South Africa)", D, V),
 "Steelpoortdrift_VIronScoping_ASX_20261005.pdf": (1200089, "SAME:Steelpoortdrift_DFS_ASX_20221004.pdf", "NEW:vr8", None, None, V),
 "AVP_BFS_ASX_20220406.pdf": (783513, 757, 329, None, None, V),
 "Murchison_Integration_ASX_20220805.pdf": (816572, "NEW", 329, "Murchison Technology Metals Project - Gabanintha North + Yarrabubba (Technology Metals Australia, now merged into AVL)", D, V),
 "RichmondJuliaCreek_Prospectus_ASX_20221209.pdf": ("NEW:rjc", 760, 332, None, None, V),
 "JuliaCreekQEM_Scoping_ASX_20240827.pdf": (1095136, "NEW", "NEW:qem", "Julia Creek Vanadium + Oil Shale Project (QEM, Queensland)", D, V),
 "VictoryBore_PFS_ASX_20231205.pdf": (799147, 762, 334, None, None, V),
 "MaracasMenchen_TR_SEC_20241030.htm": ("NEW:maracas", "NEW", 725, "Maracas Menchen Vanadium Mine (Largo, Brazil)", P, V),
 "Mustavaara_PEA_NI43101_20210610.pdf": (3891, "NEW", 489, "Mustavaara Vanadium Project (Strategic Resources, Finland)", D, V),
 "StibniteGold_TRS_SEC_20260331.htm": (310276, "NEW", 721, "Stibnite Gold-Antimony Project (Perpetua Resources, Idaho)", D, SB),
 "Hillgrove_DFS_ASX_20250506.pdf": (1095817, 710, 289, None, None, SB),
 "Costerfield_TR_NI43101_20260911.pdf": (1095528, "NEW", "NEW:alkane", "Costerfield Gold-Antimony Mine (Alkane Resources, ex-Mandalay, Victoria)", P, SB),
 "AuldCreek_PEA_NI43101_20260619.pdf": ("NEW:auld", "NEW", "NEW:rua", "Auld Creek Gold-Antimony Project, Reefton (Rua Gold, New Zealand)", D, SB),
}
SKIP = set()
SUPERSEDED = {"BatteryHill_PEA_NI43101_20220624.pdf", "Steelpoortdrift_VIronScoping_ASX_20261005.pdf"}   # rows repeat/predate the companion file; facts kept
TAXLESS = {"RichmondJuliaCreek_Prospectus_ASX_20221209.pdf", "AuldCreek_PEA_NI43101_20260619.pdf"}
DROPDEP = re.compile(r"(?i)RAW MSO|crown pillar")   # Auld Creek: keep the Final MSO set (Table 14-21 final MRE)
AUSB = {"StibniteGold_TRS_SEC_20260331.htm", "Hillgrove_DFS_ASX_20250506.pdf", "Costerfield_TR_NI43101_20260911.pdf", "AuldCreek_PEA_NI43101_20260619.pdf"}
NEW_COMPANIES = {"giyani": ("Giyani Metals Corp.", "EMM", "TSXV", MN), "blackcanyon": ("Black Canyon Ltd", "BCA", "ASX", MN),
                 "firebird": ("Firebird Metals Ltd", "FRB", "ASX", MN), "vr8": ("Vanadium Resources Ltd", "VR8", "ASX", V),
                 "qem": ("QEM Ltd", "QEM", "ASX", V), "alkane": ("Alkane Resources Ltd", "ALK", "ASX/TSX", AU), "rua": ("Rua Gold Inc.", "RUA", "TSX", AU)}
NEW_OCC = {"louisiana": ("Element 25 Louisiana HPMSM refinery site (approximate)", 30.45, -91.19, "REGIONAL", "United States", "about 30 minutes' drive from Baton Rouge (feasibility study) - approximate", MN),
           "hunan": ("Firebird HPMSM plant, Jinshi High-Tech Industrial Park, Hunan", 29.6, 111.88, "REGIONAL", "China", "Jinshi, Changde, Hunan - approximate", MN),
           "oakover": ("Oakover manganese project (Firebird; Sixty Sixer, Karen, Jay Eye)", -23.31, 120.66, "REGIONAL", "Australia", "about 85 km east of Newman - approximate", MN),
           "rjc": ("Richmond-Julia Creek (Lilyvale) vanadium deposit", -20.45, 142.85, "REGIONAL", "Australia", "about 45 km north-west of Richmond, Queensland - approximate", V),
           "maracas": ("Maracas Menchen vanadium mine (Campbell pit), Bahia", -13.44, -40.43, "TOWN_CENTROID", "Brazil", "town of Maracas; the mine is reached by road west of the town - approximate", V),
           "auld": ("Auld Creek gold-antimony deposit, Reefton", -42.148, 171.877, None, "New Zealand", "trench BZTR001 NZTM 1507181 E 5333135 N (PEA Table 9-2)", SB)}
TOTAL = re.compile(r"^\s*(project |grand |overall )?total\b|consolidated|all deposits|all areas|^project$|whole project", re.I)

def key(r):
    return ((r.get("deposit") or "").lower(), (r.get("material") or "").lower())


out = []
for f, o in objs.items():
    if f in SKIP: continue
    occ, prj, comp, pname, pstat, pcom = ASSIGN[f]
    res = [] if f in SUPERSEDED else o["resources"]   # superseded/duplicated by the companion file   # its reserve rows repeat the companion Ore Reserve release (file b)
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
        row_occ = None
        specs = []
        ironrow = pcom == MN and (g.get("Fe_pct") or 0) >= 40 and (g.get("Mn_pct") or 0) < 5   # iron-ore table (Wandanya Fe MRE)
        if g.get("Mn_pct") is not None and not ironrow: specs.append((MN, g["Mn_pct"], "% Mn", [("Mn_Mt", "Mt Mn"), ("Mn_kt", "kt Mn")]))
        else:
            m = re.search(r"(\d+(?:\.\d+)?)\s*% MnO", r.get("note") or "")
            if m and pcom == MN: specs.append((MN, float(m.group(1)), "% MnO", []))
        if g.get("V2O5_pct") is not None: specs.append((V, g["V2O5_pct"], "% V2O5", [("V2O5_Mt", "Mt V2O5"), ("V2O5_kt", "kt V2O5"), ("V2O5_t", "t V2O5"), ("V2O5_Mlb", "Mlb V2O5")]))
        if g.get("Sb_pct") is not None: specs.append((SB, g["Sb_pct"], "% Sb", [("Sb_kt", "kt Sb"), ("Sb_t", "t Sb"), ("Sb_Mlb", "Mlb Sb")]))
        if g.get("Au_gpt") is not None and f in AUSB: specs.append((AU, g["Au_gpt"], "g/t Au", [("Au_Moz", "Moz Au"), ("Au_koz", "koz Au")]))
        if (ironrow or not specs) and g.get("Fe_pct") is not None: specs.append((FE, g["Fe_pct"], "% Fe", [("Fe_Mt", "Mt Fe")]))
        specs = [x for x in specs if not (x[0] == SB and not x[1] and not any(ct.get(k) for k, _ in x[3]))] or specs   # Sb 0.0% rows (West End etc.)
        if not specs: specs.append((pcom, None, None, []))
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
        if f.startswith("LouisianaHPMSM") and x["type"] == "fs_sustaining_capex": continue   # Train 2 expansion capital, not sustaining
        if f.startswith("MaracasMenchen") and x["type"] == "fs_initial_capex": continue   # TiO2 pigment plant growth capital, not mine start-up capex
        if re.fullmatch(r"(A|US|C)\$B|EUR B", u): v, u = round(v * 1000, 1), u[:-1] + "M"; x = dict(x, text=x["text"] + " (stated in billions)")
        if x["type"] == "fs_payback" and "month" in u: v, u = round(v / 12, 2), "years"; x["text"] += " (stated in months)"
        if f in TAXLESS and x["type"].startswith(("fs_npv_posttax", "fs_irr_posttax")):
            x = dict(x, type=x["type"].replace("_posttax", ""), text=x["text"] + " (tax basis not stated in the release)")
        facts.append({"type": x["type"], "value": v, "unit": u[:30], "text": x["text"]})
    out.append({"file": f, "project": o["project"], "company": o["company"], "title": o["title"], "dtype": o["document_type"][:50], "pdate": o["pdate"],
                "pages": o.get("pages"), "char_ranges": o.get("char_ranges"), "occ": occ, "prj": prj, "comp": comp, "pname": pname, "pstat": pstat, "pcom": pcom, "rows": rows, "facts": facts,
                "flags": o.get("flags", [])})
for o in out:
    for r in o["rows"]:
        for k, n in (("gu", 20), ("cu", 20), ("class", 30), ("standard", 30), ("tu", 20)):
            assert len(r[k] or "") <= n, (o["file"], k, r[k])
out.sort(key=lambda o: str(o["prj"]).startswith("SAME:"))   # create each new project before files that attach to it
missing = set(ASSIGN) - set(objs); extra = set(objs) - set(ASSIGN) - SKIP; assert not extra, extra
json.dump({"companies": NEW_COMPANIES, "occurrences": NEW_OCC, "docs": out}, open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print("docs", len(out), "rows", sum(len(o["rows"]) for o in out), "facts", sum(len(o["facts"]) for o in out), "MISSING", missing)
for o in out: print(f"{o['file'][:44]:44s} rows {len(o['rows']):3d} facts {len(o['facts']):3d} occ {o['occ']} prj {o['prj']}")
