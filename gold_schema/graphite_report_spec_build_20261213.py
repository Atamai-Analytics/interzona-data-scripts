"""Graphite build-out (13 Dec 2026): build graphite_report_spec_20261213.json from helper extractions out_O..T.json
(34 user-approved files in D:/CriticalMineralsDB/Documents/RAG/Ingest/graphite_20261213). Same rules as nico_report_spec_build_20261213.py;
graphite grades as % TGC/Cg, contained graphite as stated; short-ton reports keep thousand short tons; Kilbourne zinc rows go to Empire State Mine.
"""
import json, re
SP = "C:/Users/dean/AppData/Local/Temp/claude/s/115530879137/scratchpad/gr/"
OUT = "C:/Users/dean/claude_lithosurfer/lithosurfer-work/gold_schema/graphite_report_spec_20261213.json"
objs = {o["file"]: o for L in "OPQRST" for o in json.load(open(SP + f"out_{L}.json", encoding="utf-8"))}
CU, AU, AG, MO, ZN, PB, CO, NI, PD, PT, SC = 1106, 1116, 1115, 1091, 1109, 1108, 1105, 1107, 1119, 1120, 1096
GR, RUT = 994, 1007
CLS = {"Proved": "Proven", "Proved+Probable": "Proven+Probable", "Total": "Measured+Indicated+Inferred"}
AGG = {"Measured+Indicated", "Total", "Proved+Probable"}
D, P, CM = "DEVELOPMENT", "PRODUCER", "CARE_AND_MAINTENANCE"
ASSIGN = {   # file: (occurrence, project, company, new project name, status, primary commodity)
 "GraphiteCreek_FS_NI43101_20250422.pdf": (579025, "NEW", 723, "Graphite Creek Project + Ohio anode plant (Graphite One, Alaska)", D, GR),
 "Molo_FS_NI43101_2026.pdf": (1199856, "NEW", "NEW:nextsource", "Molo Graphite Mine (NextSource Materials, Madagascar)", P, GR),
 "Kilbourne_TR_NI43101_20251215.pdf": (578430, "NEW", "NEW:titan", "Kilbourne Graphite Project (Titan Mining, Empire State Mines, New York)", D, GR),
 "Albany_PEA_NI43101_20260918.pdf": (611516, 3377, 523, None, None, GR),
 "Coosa_IA_SK1300_20231211.pdf": (576283, "NEW", 724, "Coosa Graphite Deposit (Westwater Resources, Alabama; feeds the Kellyton plant)", D, GR),
 "Miller_PEA_CanadaCarbon.pdf": (604361, 3310, 493, None, None, GR),
 "SantaCruz_PFS_NI43101_20200318.pdf": ("NEW:santacruz", "NEW", "NEW:southstar", "Santa Cruz Graphite Project (South Star Battery Metals, Bahia)", D, GR),
 "BissettCreek_PEA_2013.pdf": (611509, 3365, 508, None, None, GR),
 "Okanjande_PEA_NorthernGraphite.pdf": (1198713, "NEW", 508, "Okanjande Graphite Project (Northern Graphite, Namibia)", CM, GR),
 "LacDesIles_TR_NI43101_20240229.pdf": (604035, 3331, 508, None, None, GR),
 "Epanko_BFS_ASX_20260225.pdf": (1199471, "NEW", "NEW:ecograf", "Epanko Graphite Project (EcoGraf, Tanzania)", D, GR),
 "Kasiya_DFS_ASX_20260416.pdf": ("NEW:kasiya", "NEW", "NEW:sovereign", "Kasiya Rutile-Graphite Project (Sovereign Metals, Malawi)", D, RUT),
 "Chilalo_DFS_ASX_20230320.pdf": (1199403, "NEW", "NEW:evolution", "Chilalo Graphite Project (Evolution Energy Minerals, Tanzania)", D, GR),
 "Mahenge_FEED_eDFS_ASX_20221010.pdf": (1199772, "NEW", "NEW:blackrock", "Mahenge Graphite Project (Black Rock Mining, Tanzania)", D, GR),
 "Mahenge_eDFS_ASX_20190725.pdf": (1199772, "SAME:Mahenge_FEED_eDFS_ASX_20221010.pdf", "NEW:blackrock", None, None, GR),
 "Ancuabe_DFS_ASX_20171215.pdf": (1198682, "NEW", "NEW:triton", "Ancuabe Graphite Project (Triton Minerals, Mozambique)", D, GR),
 "Ancuabe_DFSupdate_ASX_20230711.pdf": (1198682, "SAME:Ancuabe_DFS_ASX_20171215.pdf", "NEW:triton", None, None, GR),
 "Nachu_BFS_ASX_20220927.pdf": (1199902, "NEW", "NEW:magnis", "Nachu Graphite Project (Magnis Energy, delisted)", D, GR),
 "Bunyu_FS_ASX_20230814.pdf": (1199382, "NEW", "NEW:volt", "Bunyu Graphite Project (Volt Resources, Tanzania)", D, GR),
 "LindiJumbo_DFS_ASX_20190307.pdf": (1199736, "NEW", "NEW:walkabout", "Lindi Jumbo Graphite Mine (Walkabout Resources, in receivership)", CM, GR),
 "Montepuez_DFS_ASX_20170215.pdf": (1199859, "NEW", "NEW:batterymin", "Montepuez Graphite Project (Battery Minerals, now Total Graphite)", D, GR),
 "Balama_ResRes_ASX_20230330.pdf": (1198683, 26, 27, None, None, GR),
 "Siviour_BAM_ASX_20230808.pdf": (1094988, "NEW", 296, "Siviour Graphite + Battery Anode Material Project (Renascor, South Australia)", D, GR),
 "Siviour_Reserve_ASX_20230824.pdf": (1094988, "SAME:Siviour_BAM_ASX_20230808.pdf", 296, None, None, GR),
 "McIntosh_PFS_ASX_20250630.pdf": (813670, 719, 450, None, None, GR),
 "KookaburraGully_PFS_ASX_20241105.pdf": (1095118, "NEW", "NEW:lincoln", "Kookaburra Gully Graphite Project (Lincoln Minerals, South Australia)", D, GR),
 "Uley2_DFS_ASX_20231211.pdf": (1132882, 720, 451, None, None, GR),
 "Munglinup_DFS_ASX_20200108.pdf": (798455, "NEW", "NEW:mrc", "Munglinup Graphite Project (Mineral Commodities, WA)", D, GR),
 "SpringdaleCollie_Scoping_ASX_20240129.pdf": (817208, "NEW", 339, "Springdale-Collie Integrated Graphite Project (International Graphite, WA)", D, GR),
 "Vittangi_DFS_ASX_20210701.pdf": (578901, 294, 437, None, None, GR),
 "Vidalia_DFS_ASX_20230427.pdf": (578738, 27, 27, None, None, GR),
 "MRC_AAM_PFS_ASX_20200921.pdf": ("NEW:moirana", "NEW", "NEW:mrc", "Active anode material plant, Mo i Rana (Mineral Commodities; PFS 2020)", D, GR),
 "Volt_Refinery_ASX_20250617.pdf": ("NEW:tuscaloosa", "NEW", "NEW:volt", "Alabama graphite refinery, Tuscaloosa (Volt Resources; scoping study 2025)", D, GR),
 "MtDromedary_Resource_ASX_20240910.pdf": (1175243, "NEW", "NEW:lithiumenergy", "Mt Dromedary Graphite Project (Lithium Energy, Queensland)", "EXPLORATION", GR),
}
SKIP = set()
EMPIRE_ZN = 578342   # Kilbourne report's zinc rows belong to the Empire State zinc mine
# resource/reserve rows taken from the newer companion file only (facts of the older study are kept)
SUPERSEDED = {"Mahenge_eDFS_ASX_20190725.pdf", "Ancuabe_DFSupdate_ASX_20230711.pdf", "Siviour_BAM_ASX_20230808.pdf"}
TAXLESS = {"Uley2_DFS_ASX_20231211.pdf"}   # release does not say pre- or post-tax
NEW_COMPANIES = {"nextsource": ("NextSource Materials Inc.", "NEXT", "TSX"), "titan": ("Titan Mining Corporation", "TI", "TSX"),
                 "southstar": ("South Star Battery Metals Corp.", "STS", "TSXV"), "ecograf": ("EcoGraf Ltd", "EGR", "ASX"),
                 "sovereign": ("Sovereign Metals Ltd", "SVM", "ASX/AIM"), "evolution": ("Evolution Energy Minerals Ltd", "EV1", "ASX"),
                 "blackrock": ("Black Rock Mining Ltd", "BKT", "ASX"), "triton": ("Triton Minerals Ltd", "TON", "ASX"),
                 "magnis": ("Magnis Energy Technologies (delisted Jan 2026)", "MNS", "ASX (delisted)"), "volt": ("Volt Resources Ltd", "VRC", "ASX"),
                 "walkabout": ("Walkabout Resources Ltd (in receivership)", "WKT", "ASX (removed)"), "batterymin": ("Battery Minerals Ltd (now Total Graphite)", "BAT", "ASX (delisted)"),
                 "lincoln": ("Lincoln Minerals Ltd", "LML", "ASX"), "mrc": ("Mineral Commodities Ltd", "MRC", "ASX"),
                 "lithiumenergy": ("Lithium Energy Ltd", "LEL", "ASX")}
NEW_OCC = {"santacruz": ("Santa Cruz graphite deposit", -16.556, -39.604, None, "Brazil", "target centre UTM 24S 435640E 8169520N (SAD69) from the Santa Cruz PFS s4", GR),
           "kasiya": ("Kasiya rutile-graphite deposit", -13.66, 33.53, "REGIONAL", "Malawi", "near Kasiya township, Lilongwe District (Sovereign DFS) - approximate", RUT),
           "moirana": ("Mo i Rana active anode material plant site (proposed)", 66.31, 14.14, "TOWN_CENTROID", "Norway", "Mo i Rana industrial area selected in MRC's 2020 PFS - town centre", GR),
           "tuscaloosa": ("Volt graphite refinery site, Tuscaloosa County Airport Industrial Park (proposed)", 33.22, -87.61, "AREA_CENTROID", "United States", "site named in Volt's Jun 2025 scoping study - approximate", GR)}

# per-commodity split: (commodity, grade key, grade unit, [(contained key, unit)])
SPLIT = [(GR, "TGC_pct", "% TGC", [("Graphite_kt", "kt graphite"), ("Graphite_Mt", "Mt graphite"), ("Graphite_t", "t graphite")]),
         (RUT, "Rutile_pct", "% rutile", [("Rutile_kt", "kt rutile")]),
         (CU, "Cu_pct", "% Cu", [("Cu_kt", "kt Cu"), ("Cu_Mlb", "Mlb Cu"), ("Cu_t", "t Cu"), ("Cu_Mt", "Mt Cu")]),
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
        extra = [f"{k} {v}" for k, v in g.items() if k in ("V2O5_pct",)]
        extra += [f"{k} {v}" for k, v in ct.items() if False]
        base = "; ".join(x for x in [r.get("deposit"), r.get("material"), (f"cut-off {r['cutoff']}" if r.get("cutoff") else None)] if x)
        note = (base + ": " if base else "") + (r.get("note") or "") + (" [" + ", ".join(extra) + "]" if extra else "") + f" (p{r.get('page')})"
        row_occ = EMPIRE_ZN if (f.startswith("Kilbourne") and ("Zn_pct" in (r.get("grades") or {}))) else None
        done = set()
        for cid, gk, gu, cks in SPLIT:
            if gk not in g or g[gk] is None or cid in done: continue
            done.add(cid)
            cont, cu = None, None
            for ck, cun in cks:
                if ct.get(ck) not in (None, 0, 0.0): cont, cu = ct[ck], cun; break   # 0.0 = rounded away in the report's units
            if tu == "M short tons" and cu and cu.startswith("kt "): cu = "k sh tons " + cu[3:]   # thousand short tons in short-ton reports
            rows.append({"commodity_id": cid, "class": CLS.get(cls, cls), "standard": (r.get("standard") or "")[:30], "eff": r.get("effective_date") or o.get("effective_date"),
                         "t": t, "tu": tu, "grade": g[gk], "gu": gu, "cont": cont, "cu": cu, "note": note.strip()[:1000], "occ": row_occ})
    facts = []
    for x in o["facts"]:
        v, u = x["value"], x["unit"]
        if v is None: continue
        if x["type"] == "fs_payback" and "month" in u: v, u = round(v / 12, 2), "years"; x["text"] += " (stated in months)"
        if f in TAXLESS and x["type"].startswith(("fs_npv_posttax", "fs_irr_posttax")):
            x = dict(x, type=x["type"].replace("_posttax", ""), text=x["text"] + " (tax basis not stated in the release)")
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
