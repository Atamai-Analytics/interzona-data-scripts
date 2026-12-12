"""Build copper_report_spec_20261212.json from the four helper extractions (out_A..D.json, page-referenced) for the copper build-out
(12 Dec 2026, same method as the rare-earth build-out). Splits each resource row into per-commodity rows (Cu, Au, Ag, Mo, Zn, Pb) using
the units the report states (no unit conversion), drops aggregate classes where class rows exist, and assigns occurrence/project/company.
"""
import json, re
SP = "C:/Users/dean/AppData/Local/Temp/claude/s/115530879137/scratchpad/cu/"
OUT = "C:/Users/dean/claude_lithosurfer/lithosurfer-work/gold_schema/copper_report_spec_20261212.json"
objs = {o["file"]: o for L in "ABCD" for o in json.load(open(SP + f"out_{L}.json", encoding="utf-8"))}
CU, AU, AG, MO, ZN, PB, CO = 1106, 1116, 1115, 1091, 1109, 1108, 1105
CLS = {"Proved": "Proven", "Proved+Probable": "Proven+Probable", "Total": "Measured+Indicated+Inferred"}
AGG = {"Measured+Indicated", "Total", "Proved+Probable"}
# file -> (occurrence, project (int | NEW | SAME:<file>), company (int | NEW:<key>), project name, status, primary commodity)
D, P = "DEVELOPMENT", "PRODUCER"
ASSIGN = {
 "Vicuna_PEA_20260216.pdf": (1483, "NEW", 695, "Vicuña Copper Project - Josemaría + Filo del Sol (Vicuña Corp: Lundin Mining / BHP)", D, CU),
 "LosAzules_FS_NI43101_20250903.pdf": (1228456, "NEW", "NEW:mcewen", "Los Azules Copper Project (McEwen Copper)", D, CU),
 "TacaTaca_TR_20251231.pdf": (1138, "NEW", 693, "Taca Taca Copper Project (First Quantum)", D, CU),
 "SantoDomingo_FS_NI43101_20240731.pdf": (1275768, "NEW", "NEW:capstone", "Santo Domingo Copper-Iron Project (Capstone Copper)", D, CU),
 "Vizcachitas_PFS_NI43101_20230220.pdf": (1277868, "NEW", "NEW:losandes", "Vizcachitas Copper-Molybdenum Project (Los Andes Copper)", D, CU),
 "CostaFuego_PFS_ASX_20250327.pdf": (1277549, "NEW", "NEW:hotchili", "Costa Fuego Copper-Gold Project (Hot Chili)", D, CU),
 "Marimaca_DFS_release_20250825.pdf": (1228515, "NEW", "NEW:marimaca", "Marimaca Oxide Deposit (Marimaca Copper)", D, CU),
 "CopperWorld_DFS_NI43101_20260930.htm": (339342, "NEW", 541, "Copper World Project (Hudbay Minerals / Mitsubishi)", D, CU),
 "Florence_TR_NI43101_20230315.htm": (578348, "NEW", "NEW:taseko", "Florence Copper (Taseko Mines)", P, CU),
 "SantaCruz_PFS_SK1300_20260923.htm": (408326, "NEW", "NEW:ivanhoeelectric", "Santa Cruz Copper Project (Ivanhoe Electric)", D, CU),
 "EvaCopper_TRS_SK1300_20260630.htm": (1095819, "NEW", "NEW:harmony", "Eva Copper Project (Harmony Gold)", D, CU),
 "Pebble_PEA_NI43101_20230821.pdf": (531533, "NEW", "NEW:northerndynasty", "Pebble Copper-Gold-Molybdenum Project (Northern Dynasty Minerals)", "EXPLORATION", CU),
 "KSM_PFS_PEA_NI43101_20220808.pdf": (611591, 3507, 600, None, None, CU),
 "Cascabel_PFS_NI43101_20231231.pdf": (1228525, "NEW", "NEW:solgold", "Cascabel (Alpala) Copper-Gold Project (SolGold / Jiangxi Copper)", D, CU),
 "Warintza_PFS_NI43101_20251101.pdf": (1277877, "NEW", "NEW:solaris", "Warintza Copper-Molybdenum Project (Solaris Resources)", D, CU),
 "RekoDiq_FS_NI43101_20241231.pdf": (1222810, "NEW", 700, "Reko Diq Copper-Gold Project (Barrick / Pakistan)", D, CU),
 "Kharmagtai_PFS_ASX_20241014.pdf": (1226512, "NEW", "NEW:xanadu", "Kharmagtai Copper-Gold Project (Xanadu Mines / Zijin)", D, CU),
 "Kharmagtai_OreReserve_MRE_ASX_20241014.pdf": (1226512, "SAME:Kharmagtai_PFS_ASX_20241014.pdf", "NEW:xanadu", None, None, CU),
 "Caravel_DFS_ASX_20261130.pdf": (817611, "NEW", "NEW:caravel", "Caravel Copper Project (Caravel Minerals)", D, CU),
 "Hillside_OFS_ASX_20221214.pdf": (1095449, "NEW", "NEW:rex", "Hillside Copper-Gold Project (Rex Minerals)", D, CU),
 "Hillside_MRE_OreReserve_ASX_20221214.pdf": (1095449, "SAME:Hillside_OFS_ASX_20221214.pdf", "NEW:rex", None, None, CU),
 "Kalkaroo_PFS_ASX_20190618.pdf": (1095667, "NEW", "NEW:havilah", "Kalkaroo Copper-Gold Project (Havilah Resources / Sandfire)", D, CU),
 "Kalkaroo_MRE_OreReserve_clarification_ASX_20250326.pdf": (1095667, "SAME:Kalkaroo_PFS_ASX_20190618.pdf", "NEW:havilah", None, None, CU),
 "Havieron_FS_ASX_20251201.pdf": (816948, "NEW", 327, "Havieron Gold-Copper Project (Greatland Resources)", D, AU),
 "Greatland_OreReserve_ASX_20260629.pdf": (816948, "SAME:Havieron_FS_ASX_20251201.pdf", 327, None, None, AU),
 "Winu_RioTinto_MRE_ASX_20250220.pdf": (817194, "NEW", 32, "Winu Copper-Gold Project (Rio Tinto / Sumitomo Metal Mining)", "EXPLORATION", CU),
 "Motheo_MRE_OreReserve_ASX_20260826.pdf": (1244769, "NEW", "NEW:sandfire", "Motheo Copper Mine (Sandfire Resources)", P, CU),
 "Nifty_PFS_ASX_20241127.pdf": (796999, "NEW", "NEW:cyprium", "Nifty Copper Complex (Cyprium Metals)", D, CU),
 "WhimCreek_DFS_update_ASX_20260224.pdf": (783337, "NEW", "NEW:anax", "Whim Creek Copper-Zinc Project (Anax Metals)", D, CU),
}
TELFER = 796993   # Greatland reserve rows labelled Telfer go to the Telfer occurrence, not Havieron
NEW_COMPANIES = {
 "mcewen": ("McEwen Inc. (McEwen Copper)", "MUX", "NYSE"), "capstone": ("Capstone Copper Corp.", "CS", "TSX"),
 "losandes": ("Los Andes Copper Ltd.", "LA", "TSXV"), "hotchili": ("Hot Chili Ltd", "HCH", "ASX"), "marimaca": ("Marimaca Copper Corp.", "MARI", "TSX"),
 "taseko": ("Taseko Mines Ltd.", "TKO", "TSX"), "ivanhoeelectric": ("Ivanhoe Electric Inc.", "IE", "NYSE American"),
 "harmony": ("Harmony Gold Mining Company Ltd", "HMY", "NYSE"), "northerndynasty": ("Northern Dynasty Minerals Ltd.", "NDM", "TSX"),
 "solgold": ("SolGold plc (Jiangxi Copper)", "SOLG", "LSE"), "solaris": ("Solaris Resources Inc.", "SLS", "TSX"),
 "xanadu": ("Xanadu Mines Ltd", "XAM", "ASX (delisted 2025)"), "caravel": ("Caravel Minerals Ltd", "CVV", "ASX"),
 "rex": ("Rex Minerals Ltd", "RXM", "ASX (delisted 2024)"), "havilah": ("Havilah Resources Ltd", "HAV", "ASX"),
 "sandfire": ("Sandfire Resources Ltd", "SFR", "ASX"), "cyprium": ("Cyprium Metals Ltd", "CYM", "ASX"), "anax": ("Anax Metals Ltd", "ANX", "ASX")}

# per-commodity split: (commodity, grade key, grade unit, [(contained key, unit)])
SPLIT = [(CU, "Cu_pct", "% Cu", [("Cu_kt", "kt Cu"), ("Cu_Mlb", "Mlb Cu"), ("Cu_Blb", "Blb Cu"), ("Cu_Mt", "Mt Cu")]),
         (AU, "Au_gpt", "g/t Au", [("Au_koz", "koz Au"), ("Au_Moz", "Moz Au")]),
         (AG, "Ag_gpt", "g/t Ag", [("Ag_Moz", "Moz Ag"), ("Ag_koz", "koz Ag")]),
         (MO, "Mo_ppm", "ppm Mo", [("Mo_kt", "kt Mo"), ("Mo_Mlb", "Mlb Mo")]),
         (MO, "Mo_pct", "% Mo", [("Mo_kt", "kt Mo"), ("Mo_Mlb", "Mlb Mo")]),
         (ZN, "Zn_pct", "% Zn", []), (PB, "Pb_pct", "% Pb", []), (CO, "Co_pct", "% Co", [("Co_t", "t Co")])]
TOTAL = re.compile(r"total|consolidated|all deposits|project", re.I)


def key(r):
    return ((r.get("deposit") or "").lower(), (r.get("material") or "").lower())


out = []
for f, o in objs.items():
    occ, prj, comp, pname, pstat, pcom = ASSIGN[f]
    res = o["resources"]
    has_cls = {(key(r), r["class"] in ("Proved", "Probable")) for r in res if r["class"] not in AGG}
    rows = []
    has_dep = any(r.get("deposit") and not TOTAL.search(r["deposit"]) for r in res)
    for r in res:
        cls = r["class"]
        if f == "Kharmagtai_PFS_ASX_20241014.pdf": continue          # same tables as the companion reserve/MRE release, kept there by deposit
        if has_dep and (not r.get("deposit") or TOTAL.search(r["deposit"])): continue   # project totals duplicate the deposit rows
        if cls in AGG and (key(r), cls == "Proved+Probable") in has_cls:
            continue                                   # aggregate already covered by class rows
        t, tu = r.get("Mt"), "Mt"
        if t is None and r.get("Mst") is not None: t, tu = r["Mst"], "M short tons"
        if t is None: continue
        g, ct = r.get("grades") or {}, r.get("contained") or {}
        extra = [f"{k} {v}" for k, v in g.items() if k in ("CuEq_pct", "CuAS_pct", "CuCN_pct", "CuRes_pct", "CuSol_pct")]
        extra += [f"{k} {v}" for k, v in ct.items() if k.startswith("CuEq")]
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
missing = set(ASSIGN) - set(objs)
json.dump({"companies": NEW_COMPANIES, "docs": out}, open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print("docs", len(out), "rows", sum(len(o["rows"]) for o in out), "facts", sum(len(o["facts"]) for o in out), "MISSING", missing)
for o in out: print(f"{o['file'][:44]:44s} rows {len(o['rows']):3d} facts {len(o['facts']):3d} occ {o['occ']} prj {o['prj']}")
