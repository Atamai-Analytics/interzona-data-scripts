"""Nickel + cobalt build-out (13 Dec 2026): build nico_report_spec_20261213.json from helper extractions out_J..N.json
(31 user-approved files in D:/CriticalMineralsDB/Documents/RAG/Ingest/nico_20261212; Broken Hill Cobalt note left out - no figures).
Same rules as copper2_report_spec_build_20261212.py; adds Sc, Co_kt/Co_Mlb, Ni_t, PGM koz and new occurrences for Jaguar + Araguaia.
"""
import json, re
SP = "C:/Users/dean/AppData/Local/Temp/claude/s/115530879137/scratchpad/nico/"
OUT = "C:/Users/dean/claude_lithosurfer/lithosurfer-work/gold_schema/nico_report_spec_20261213.json"
objs = {o["file"]: o for L in "JKLMN" for o in json.load(open(SP + f"out_{L}.json", encoding="utf-8"))}
CU, AU, AG, MO, ZN, PB, CO, NI, PD, PT, SC = 1106, 1116, 1115, 1091, 1109, 1108, 1105, 1107, 1119, 1120, 1096
CLS = {"Proved": "Proven", "Proved+Probable": "Proven+Probable", "Total": "Measured+Indicated+Inferred"}
AGG = {"Measured+Indicated", "Total", "Proved+Probable"}
D, P, CM = "DEVELOPMENT", "PRODUCER", "CARE_AND_MAINTENANCE"
ASSIGN = {   # file: (occurrence, project, company, new project name, status, primary commodity)
 "Kabanga_FS_SK1300_202507.pdf": (1197689, "NEW", "NEW:lifezone", "Kabanga Nickel Project (Lifezone Metals, Tanzania)", D, NI),
 "Baptiste_PFS_NI43101_20231018.pdf": (611583, 3494, 588, None, None, NI),
 "Turnagain_PFS_NI43101_20231023.pdf": (611589, 3504, 597, None, None, NI),
 "Shakespeare_FS_NI43101_20220317.pdf": (1417121, 3375, 520, None, None, NI),
 "IdahoCobalt_BFS_NI43101_20201113.pdf": (392533, "NEW", "NEW:jervois", "Idaho Cobalt Operations (Jervois Global)", CM, CO),
 "IronCreek_MRE_NI43101_20230310.pdf": (366185, "NEW", 538, "Iron Creek Cobalt-Copper Project (Electra Battery Materials)", "EXPLORATION", CO),
 "Araguaia_FS_NI43101_20210401.pdf": ("NEW:araguaia", "NEW", "NEW:horizonte", "Araguaia Ferronickel Project (Horizonte Minerals, in administration)", D, NI),
 "Vermelho_PFS_NI43101_20210401.pdf": (363373, "NEW", "NEW:horizonte", "Vermelho Nickel-Cobalt Project (Horizonte Minerals, in administration)", D, NI),
 "Kenbridge_PEA_NI43101_20220826.pdf": (1418428, 3387, 532, None, None, NI),
 "Tamarack_PEA_NI43101_2021.pdf": (578707, "NEW", "NEW:talon", "Tamarack Nickel Project (Talon Metals, Minnesota)", D, NI),
 "Tamarack_TR_NI43101_20221102.pdf": (578707, "SAME:Tamarack_PEA_NI43101_2021.pdf", "NEW:talon", None, None, NI),
 "EagleMine_TR_NI43101_20260430.pdf": (575174, "NEW", "NEW:talon", "Eagle Nickel-Copper Mine (Talon Metals, ex-Lundin; Michigan)", P, NI),
 "Ravensthorpe_TR_NI43101_2022.pdf": (798745, "NEW", 693, "Ravensthorpe Nickel Operations (First Quantum)", CM, NI),
 "Reid_MRE_NI43101_20260227.pdf": (1418457, "NEW", 521, "Reid Nickel Sulphide Project (Canada Nickel)", "EXPLORATION", NI),
 "Mann_MRE_NI43101_20250729.pdf": (1414893, "NEW", 521, "Mann Nickel Sulphide Project (Canada Nickel 80% / Noble 20%)", "EXPLORATION", NI),
 "FergusonLake_MRE_NI43101_20240503.pdf": (611606, 3545, 624, None, None, NI),
 "NiWest_DFS_ASX_20241121.pdf": (786896, 714, 293, None, None, NI),
 "NiWest_DFS_booklet_2025.pdf": (786896, 714, 293, None, None, NI),
 "Jaguar_VE_update_ASX_202505.pdf": ("NEW:jaguar", "NEW", "NEW:centaurus", "Jaguar Nickel Sulphide Project (Centaurus Metals, Brazil)", D, NI),
 "Jaguar_FS_ASX_20240702.pdf": ("NEW:jaguar", "SAME:Jaguar_VE_update_ASX_202505.pdf", "NEW:centaurus", None, None, NI),
 "KalgoorlieNickel_PFS_ASX_20230705.pdf": (797047, 713, 292, None, None, NI),
 "Wingellina_PFS_ASX_20221222.pdf": (783341, 715, 294, None, None, NI),
 "WestMusgrave_FS_ASX_20220923.pdf": (811374, "NEW", 557, "West Musgrave (Nebo-Babel) Nickel-Copper Project (BHP, ex-OZ Minerals; construction suspended)", CM, NI),
 "Sunrise_DFS_ASX_20180625.pdf": (1095939, "NEW", 316, "Sunrise Nickel-Cobalt-Scandium Project (Sunrise Energy Metals, NSW)", D, NI),
 "Sunrise_PEP_ASX_20200928.pdf": (1095939, "SAME:Sunrise_DFS_ASX_20180625.pdf", 316, None, None, NI),
 "Kambalda_DFS_ASX_20200325a.pdf": (800626, "NEW", 524, "Kambalda Nickel Operations - Cassini (Mincor, now Wyloo)", CM, NI),
 "Kambalda_DFS_ASX_20200325b.pdf": (800626, "SAME:Kambalda_DFS_ASX_20200325a.pdf", 524, None, None, NI),
 "MtThirsty_PFS_ASX_20200220.pdf": (801363, "NEW", "NEW:conico", "Mt Thirsty Cobalt-Nickel Project (Conico / Greenstone JV)", D, CO),
 "NovaBollinger_IGO_FY26_MROR_20260827.pdf": (812955, "NEW", 705, "Nova-Bollinger Nickel-Copper-Cobalt Operation (IGO)", P, NI),
 "Hengjaya_MRE_NickelIndustries_20260219.pdf": (1225025, "NEW", 707, "Hengjaya Nickel Mine (Nickel Industries 80%, Indonesia)", P, NI),
}
SKIP = {"BrokenHillCobalt_PFS_ASX_20180704.pdf",   # JV partner's note, no figures
        "NiWest_DFS_booklet_2025.pdf"}             # same DFS executive summary as pages 62-96 of the ASX release
TELFER = None
# resource/reserve rows taken from the newer companion file only (facts of the older study are kept)
SUPERSEDED = {"Kambalda_DFS_ASX_20200325a.pdf", "Jaguar_FS_ASX_20240702.pdf", "Tamarack_PEA_NI43101_2021.pdf", "Sunrise_DFS_ASX_20180625.pdf"}
NEW_COMPANIES = {"lifezone": ("Lifezone Metals Ltd", "LZM", "NYSE"), "jervois": ("Jervois Global Ltd", "JRV", "ASX (delisted 2025)"),
                 "horizonte": ("Horizonte Minerals Plc (in administration)", "HZM", "AIM/TSX (suspended)"), "talon": ("Talon Metals Corp.", "TLO", "TSX"),
                 "centaurus": ("Centaurus Metals Ltd", "CTM", "ASX"), "conico": ("Conico Ltd", "CNJ", "ASX")}
NEW_OCC = {"jaguar": ("Jaguar nickel sulphide deposit", -6.479, -51.187, "REGIONAL", "Brazil", "about 15 km NW of Vale's Onca Puma (Centaurus FS, Jul 2024 - approximate)"),
           "araguaia": ("Araguaia nickel laterite (Araguaia Sul)", -7.902, -49.433, None, "Brazil", "ANS centre as stated in the Araguaia FS s4 (SAD69)")}

# per-commodity split: (commodity, grade key, grade unit, [(contained key, unit)])
SPLIT = [(CU, "Cu_pct", "% Cu", [("Cu_kt", "kt Cu"), ("Cu_Mlb", "Mlb Cu"), ("Cu_t", "t Cu"), ("Cu_Mt", "Mt Cu")]),
         (AU, "Au_gpt", "g/t Au", [("Au_koz", "koz Au"), ("Au_Moz", "Moz Au")]),
         (AG, "Ag_gpt", "g/t Ag", [("Ag_Moz", "Moz Ag"), ("Ag_koz", "koz Ag")]),
         (MO, "Mo_ppm", "ppm Mo", [("Mo_kt", "kt Mo"), ("Mo_Mlb", "Mlb Mo")]),
         (MO, "Mo_pct", "% Mo", [("Mo_kt", "kt Mo"), ("Mo_Mlb", "Mlb Mo")]),
         (ZN, "Zn_pct", "% Zn", [("Zn_kt", "kt Zn")]), (PB, "Pb_pct", "% Pb", [("Pb_kt", "kt Pb")]), (CO, "Co_pct", "% Co", [("Co_kt", "kt Co"), ("Co_t", "t Co"), ("Co_Mlb", "Mlb Co")]),
         (CO, "Co_ppm", "ppm Co", [("Co_kt", "kt Co"), ("Co_t", "t Co"), ("Co_Mlb", "Mlb Co")]), (NI, "Ni_pct", "% Ni", [("Ni_kt", "kt Ni"), ("Ni_Mlb", "Mlb Ni"), ("Ni_t", "t Ni")]),
         (PT, "Pt_gpt", "g/t Pt", [("Pt_koz", "koz Pt")]), (PD, "Pd_gpt", "g/t Pd", [("Pd_koz", "koz Pd")]), (SC, "Sc_ppm", "ppm Sc", [("Sc_t", "t Sc")])]
TOTAL = re.compile(r"total|consolidated|all deposits|project", re.I)


def key(r):
    return ((r.get("deposit") or "").lower(), (r.get("material") or "").lower())


out = []
for f, o in objs.items():
    if f in SKIP: continue
    occ, prj, comp, pname, pstat, pcom = ASSIGN[f]
    res = [] if f in SUPERSEDED else o["resources"]   # superseded/duplicated by the companion file   # its reserve rows repeat the companion Ore Reserve release (file b)
    has_cls = {(key(r), r["class"] in ("Proved", "Probable")) for r in res if r["class"] not in AGG}
    rows = []
    has_dep = any(r.get("deposit") and not TOTAL.search(r["deposit"]) and "stockpile" not in r["deposit"].lower() for r in res)   # a stockpile line is not a deposit breakdown
    for r in res:
        cls = r["class"]
        if has_dep and (not r.get("deposit") or TOTAL.search(r["deposit"])): continue   # project totals duplicate the deposit rows
        if cls in AGG and (key(r), cls == "Proved+Probable") in has_cls:
            continue                                   # aggregate already covered by class rows
        t, tu = r.get("Mt"), "Mt"
        if t is None and r.get("Mst") is not None: t, tu = r["Mst"], "M short tons"
        if t is None: continue
        g, ct = r.get("grades") or {}, r.get("contained") or {}
        extra = [f"{k} {v}" for k, v in g.items() if k in ("NiEq_pct", "Fe_pct", "MgO_pct")]
        extra += [f"{k} {v}" for k, v in ct.items() if k.startswith("NiEq")]
        base = "; ".join(x for x in [r.get("deposit"), r.get("material"), (f"cut-off {r['cutoff']}" if r.get("cutoff") else None)] if x)
        note = (base + ": " if base else "") + (r.get("note") or "") + (" [" + ", ".join(extra) + "]" if extra else "") + f" (p{r.get('page')})"
        row_occ = TELFER if (f.startswith("Greatland") and "telfer" in (r.get("deposit") or "").lower()) else None
        if f.startswith("Greatland") and row_occ is None and "havieron" not in (r.get("deposit") or "").lower():
            continue                                   # other Greatland assets not in scope
        done = set()
        for cid, gk, gu, cks in SPLIT:
            if gk not in g or g[gk] is None or cid in done: continue
            done.add(cid)
            cont, cu = None, None
            for ck, cun in cks:
                if ct.get(ck) not in (None, 0, 0.0): cont, cu = ct[ck], cun; break   # 0.0 = rounded away in the report's units
            rows.append({"commodity_id": cid, "class": CLS.get(cls, cls), "standard": (r.get("standard") or "")[:30], "eff": r.get("effective_date") or o.get("effective_date"),
                         "t": t, "tu": tu, "grade": g[gk], "gu": gu, "cont": cont, "cu": cu, "note": note.strip()[:1000], "occ": row_occ})
    facts = []
    for x in o["facts"]:
        v, u = x["value"], x["unit"]
        if v is None: continue
        if x["type"] == "fs_payback" and "month" in u: v, u = round(v / 12, 2), "years"; x["text"] += " (stated in months)"
        facts.append({"type": x["type"], "value": v, "unit": u[:30], "text": x["text"]})
    out.append({"file": f, "project": o["project"], "company": o["company"], "title": o["title"], "dtype": o["document_type"][:50], "pdate": o["pdate"],
                "pages": o.get("pages"), "occ": occ, "prj": prj, "comp": comp, "pname": pname, "pstat": pstat, "pcom": pcom, "rows": rows, "facts": facts,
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
