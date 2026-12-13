"""Lithium build-out (13 Dec 2026): build lithium_report_spec_20261213.json from helper extractions out_A..G.json
(43 user-approved files in D:/CriticalMineralsDB/Documents/RAG/Ingest/lithium_20261213; SEC exhibits read via txt/<name>.txt).
Same rules as graphite_report_spec_build_20261213.py. Li2O / Li ppm / Li mg/L grades, contained LCE/Li2O/Li as stated; brine rows use
brine volume (Mm3) or no tonnage when the report states contained LCE only; tantalum (Ta2O5) and Rhyolite Ridge boron as separate rows.
"""
import json, re
SP = "C:/Users/dean/AppData/Local/Temp/claude/s/115530879137/scratchpad/li/"
OUT = "C:/Users/dean/claude_lithosurfer/lithosurfer-work/gold_schema/lithium_report_spec_20261213.json"
objs = {o["file"]: o for L in "ABCDEFG" for o in json.load(open(SP + f"out_{L}.json", encoding="utf-8"))}
CU, AU, AG, MO, ZN, PB, CO, NI, PD, PT, SC = 1106, 1116, 1115, 1091, 1109, 1108, 1105, 1107, 1119, 1120, 1096
LI, TA, B = 1089, 1099, 1144
CLS = {"Proved": "Proven", "Proven": "Proven", "Proved+Probable": "Proven+Probable", "Total": "Measured+Indicated+Inferred"}
AGG = {"Measured+Indicated", "Total", "Proved+Probable"}
D, P, CM = "DEVELOPMENT", "PRODUCER", "CARE_AND_MAINTENANCE"
EX = "EXPLORATION"
ASSIGN = {   # file: (occurrence, project, company, new project name, status, primary commodity)
 "TabbaTabba_DFS_ASX_20261026.pdf": (783316, 727, 303, None, None, LI),
 "MtIda_Scoping_ASX_20261117.pdf": (820906, "NEW", "NEW:delta", "Mt Ida Lithium Project (Delta Lithium, WA)", D, LI),
 "MannaNova_Integration_ASX_20260916.pdf": (817229, 725, 302, None, None, LI),
 "Manna_DFS_ASX_20251204.pdf": (817229, 725, 302, None, None, LI),
 "Pilgangoora_P2000_FSFID_ASX_20261016.pdf": (412531, 726, 12, None, None, LI),
 "Pilgangoora_P2000_PFS_ASX_20240621.pdf": (412531, 726, 12, None, None, LI),
 "KathleenValley_DFS_ASX_20211111.pdf": (817113, "NEW", 13, "Kathleen Valley Lithium Operation (Liontown, WA)", P, LI),
 "KathleenValley_ExpansionFID_ASX_20260930.pdf": (817113, "SAME:KathleenValley_DFS_ASX_20211111.pdf", 13, None, None, LI),
 "Finniss_Restart_ASX_20250514.pdf": (1180371, 724, 301, None, None, LI),
 "Ewoyaa_DFS_ASX_20230629.pdf": (1184234, "NEW", "NEW:atlantic", "Ewoyaa Lithium Project (Atlantic Lithium, Ghana)", D, LI),
 "Goulamina_DFSupdate_ASX_20211206.pdf": (1199533, "NEW", 698, "Goulamina Lithium Mine (Ganfeng; DFS by Firefinch, later Leo Lithium)", P, LI),
 "Manono_DFS_ASX_20200421.pdf": (1199798, "NEW", "NEW:avz", "Manono Lithium-Tin Project (AVZ Minerals DFS; ownership disputed with DRC/Zijin)", D, LI),
 "Arcadia_DOFS_ASX_20211214.pdf": (1248921, "NEW", 701, "Arcadia Lithium Mine (Huayou; DFS by Prospect Resources)", P, LI),
 "Karibib_DFSupdate_ASX_20231030.pdf": (1184236, "NEW", "NEW:lepidico", "Karibib Lithium Project + Abu Dhabi chemical plant (Lepidico, in administration)", D, LI),
 "CauchariOlaroz_TRS_SEC_20260319.htm": (1078, "NEW", "NEW:litharg", "Cauchari-Olaroz Lithium Operation (Minera Exar: Lithium Argentina / Ganfeng)", P, LI),
 "PPG_Scoping_SEC_20260319.htm": (3081, "NEW", "NEW:litharg", "Pozuelos-Pastos Grandes (PPG) Lithium Project (Lithium Argentina / Ganfeng)", D, LI),
 "Fenix_PFS_TRS_SEC_20231114.htm": (1899, 119, 32, None, None, LI),
 "SalDeVida_TRS_SEC_20231115.htm": (1900, 123, 32, None, None, LI),
 "Olaroz_TRS_SEC_20231115.htm": (1003, 120, 32, None, None, LI),
 "CauchariAllkem_TRS_SEC_20231115.htm": (1078, 121, 32, None, None, LI),
 "AtacamaAlbemarle_PFS_TRS_SEC_20260209.htm": (576473, "NEW", 9, "Salar de Atacama lithium operation (Albemarle)", P, LI),
 "Kachi_DFS_ASX_20231219.pdf": (1937, "NEW", "NEW:lake", "Kachi Lithium Project (Lake Resources, Argentina)", D, LI),
 "Arizaro_PFS_NI43101_20240722.pdf": (1179, "NEW", "NEW:lithchile", "Salar de Arizaro Lithium Project (Lithium Chile, Argentina)", D, LI),
 "ThackerPass_FS_SK1300_20241231.pdf": (578715, "NEW", 716, "Thacker Pass Lithium Project (Lithium Americas, Nevada)", D, LI),
 "RhyoliteRidge_TRS_SEC_20260425.htm": (578618, "NEW", 719, "Rhyolite Ridge Lithium-Boron Project (ioneer, Nevada)", D, LI),
 "SWArkansas_DFS_NI43101_20250903.pdf": (1184241, "NEW", 718, "South West Arkansas Lithium Project (Smackover Lithium: Standard Lithium / Equinor)", D, LI),
 "Franklin_PEA_SEC_20260720.htm": ("NEW:franklin", "NEW", 718, "Franklin Lithium Project, East Texas (Standard Lithium / Equinor)", D, LI),
 "AngelIsland_FS_NI43101_20260103.pdf": (1184240, "NEW", "NEW:century", "Angel Island Lithium Project, Clayton Valley (Century Lithium, Nevada)", D, LI),
 "TonopahFlats_PFS_SEC_20250904.htm": (578723, "NEW", "NEW:abtc", "Tonopah Flats Lithium Project (American Battery Technology Co, Nevada)", D, LI),
 "McDermitt_PFS_ASX_20241119.pdf": ("NEW:mcdermitt", "NEW", "NEW:jindalee", "McDermitt Lithium Project (Jindalee Lithium, Oregon)", D, LI),
 "CarolinaLithium_DFS_TRS_SEC_20230420.htm": (1275623, "NEW", 6, "Carolina Lithium Project (Elevra, ex-Piedmont; on hold)", D, LI),
 "Clearwater_PFS_NI43101_20240620.pdf": (611561, 3471, 569, None, None, LI),
 "LakeSuperior_PEA_Avalon_202409.pdf": (611539, 3414, 465, None, None, LI),
 "Root_PEA_ASX_20250409.pdf": (1410891, "NEW", 528, "Root Lithium Project (Green Technology Metals, Ontario)", D, LI),
 "Seymour_PEA_ASX_20250221.pdf": (611521, 3382, 528, None, None, LI),
 "Adina_Scoping_ASX_20240917.pdf": (601063, 3301, 485, None, None, LI),
 "GrotaDoCirilo_TR_SEC_20250331.htm": (1276105, "NEW", 717, "Grota do Cirilo Lithium Operation (Sigma Lithium, Brazil)", P, LI),
 "Bandeira_DFSupdate_NI43101_20251031.pdf": (1184250, "NEW", "NEW:lithionic", "Bandeira Lithium Project (Lithium Ionic, Brazil)", D, LI),
 "Neves_FS_SEC_20250730.htm": ("NEW:neves", "NEW", "NEW:atlas", "Neves Lithium Project (Atlas Lithium, Brazil)", D, LI),
 "Colina_PEA_ASX_20230928.pdf": ("NEW:colina", "NEW", 12, "Colina Lithium Project, Salinas (PLS; ex-Latin Resources, Brazil)", D, LI),
 "Wolfsberg_DFS_ASX_20230308.pdf": (576467, "NEW", 753, "Wolfsberg Lithium Project (Critical Metals Corp, ex-European Lithium, Austria)", D, LI),
 "SanJose_Scoping_ASX_20231109.pdf": ("NEW:sanjose", "NEW", "NEW:infinity", "San Jose Lithium Project, Caceres (Infinity Lithium, Spain)", D, LI),
 "Guben_FEL3_RockTech_20230515.pdf": (578880, 270, 427, None, None, LI),
}
SKIP = set()
EMPIRE_ZN = None
# resource/reserve rows taken from the newer companion file only (facts of the older study are kept)
SUPERSEDED = {"Manna_DFS_ASX_20251204.pdf", "Pilgangoora_P2000_PFS_ASX_20240621.pdf", "KathleenValley_DFS_ASX_20211111.pdf"}
TAXLESS = set()
NEW_COMPANIES = {"delta": ("Delta Lithium Ltd", "DLI", "ASX"), "atlantic": ("Atlantic Lithium Ltd", "A11", "ASX/AIM"),
                 "avz": ("AVZ Minerals Ltd", "AVZ", "ASX (suspended)"), "lepidico": ("Lepidico Ltd (in administration)", "LPD", "ASX (suspended)"),
                 "litharg": ("Lithium Argentina AG", "LAR", "TSX/NYSE"), "lake": ("Lake Resources NL", "LKE", "ASX"),
                 "lithchile": ("Lithium Chile Inc.", "LITH", "TSXV"), "century": ("Century Lithium Corp.", "LCE", "TSXV"),
                 "abtc": ("American Battery Technology Company", "ABAT", "NASDAQ"), "jindalee": ("Jindalee Lithium Ltd", "JLL", "ASX"),
                 "lithionic": ("Lithium Ionic Corp.", "LTH", "TSXV"), "atlas": ("Atlas Lithium Corporation", "ATLX", "NASDAQ"),
                 "infinity": ("Infinity Lithium Corporation Ltd", "INF", "ASX")}
NEW_OCC = {"franklin": ("Franklin lithium brine project centre (Smackover, East Texas)", 33.148, -95.221, "AREA_CENTROID", "United States", "project centre 4.5 km south of Mount Vernon, Texas (Franklin PEA s4)", LI),
           "mcdermitt": ("McDermitt lithium claystone deposit (Jindalee)", 41.99, -117.85, "REGIONAL", "United States", "McDermitt caldera, Malheur County, Oregon - approximate", LI),
           "neves": ("Neves lithium pegmatite project (Atlas Lithium)", -16.967, -41.9, None, "Brazil", "16 58 S, 41 54 W from the Neves S-K 1300 report", LI),
           "colina": ("Colina lithium pegmatite deposit, Salinas", -16.117, -42.117, None, "Brazil", "16 07 S, 42 07 W from the Colina PEA", LI),
           "sanjose": ("San Jose (Valdeflores) lithium deposit, Caceres", 39.45, -6.34, "REGIONAL", "Spain", "Valdeflores, south-east of Caceres - approximate", LI)}

# per-commodity split: (commodity, grade key, grade unit, [(contained key, unit)])
SPLIT = [(LI, "Li2O_pct", "% Li2O", [("Li2O_kt", "kt Li2O"), ("Li2O_Mt", "Mt Li2O"), ("LCE_kt", "kt LCE"), ("LCE_Mt", "Mt LCE"), ("LCE_t", "t LCE"), ("Li_kt", "kt Li"), ("Li_t", "t Li")]),
         (LI, "Li_ppm", "ppm Li", [("LCE_kt", "kt LCE"), ("LCE_Mt", "Mt LCE"), ("LCE_t", "t LCE"), ("Li_kt", "kt Li"), ("Li_t", "t Li"), ("Li2O_kt", "kt Li2O")]),
         (LI, "Li_mgL", "mg/L Li", [("LCE_kt", "kt LCE"), ("LCE_Mt", "Mt LCE"), ("LCE_t", "t LCE"), ("Li_kt", "kt Li"), ("Li_t", "t Li"), ("Li2O_kt", "kt Li2O")]),
         (TA, "Ta2O5_ppm", "ppm Ta2O5", [("Ta2O5_t", "t Ta2O5"), ("Ta2O5_klb", "klb Ta2O5")]),
         (B, "B_ppm", "ppm B", [("H3BO3_kt", "kt H3BO3")])]
LI_NOGRADE = [("LCE_kt", "kt LCE"), ("LCE_Mt", "Mt LCE"), ("LCE_t", "t LCE"), ("Li_kt", "kt Li"), ("Li_t", "t Li"), ("Li2O_kt", "kt Li2O")]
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
    PERIOD = re.compile(r"(?i)\byears?\b|wellfield")   # time-period / wellfield labels are not a deposit breakdown
    def isres(r): return r["class"] in ("Proved", "Proven", "Probable", "Proved+Probable")
    def realdep(r): return not re.search(r"(?i)subset of|\(part of the", r.get("note") or "") and r.get("deposit") and not TOTAL.search(r["deposit"]) and "stockpile" not in r["deposit"].lower() and not PERIOD.search(r["deposit"])
    has_dep = {k: any(realdep(r) for r in res if isres(r) == k) for k in (True, False)}
    notes = [(r.get("note") or "") for r in res]
    both = any(re.search(r"(?i)inclusive", n) for n in notes) and any(re.search(r"(?i)exclusive", n) for n in notes)
    for r in res:
        cls = r["class"]
        n0 = r.get("note") or ""
        if re.search(r"(?i)subset of|\(part of the", n0): continue          # a subset row repeats part of another row
        if both and re.search(r"(?i)exclusive", n0) and not re.search(r"(?i)inclusive", n0): continue   # keep the inclusive table only
        if has_dep[isres(r)] and not realdep(r) and not (r.get("deposit") and PERIOD.search(r["deposit"])): continue   # project totals duplicate the deposit rows
        if cls in AGG and (key(r), cls == "Proved+Probable") in has_cls:
            continue                                   # aggregate already covered by class rows
        t, tu = r.get("Mt"), "Mt"
        if t is None and r.get("Mst") is not None: t, tu = r["Mst"], "M short tons"
        if t is None and r.get("brine_Mm3") is not None: t, tu = r["brine_Mm3"], "Mm3 brine"
        if t is None: tu = None
        g, ct = r.get("grades") or {}, r.get("contained") or {}
        extra = [f"{k} {v}" for k, v in g.items() if k in ("Sn_pct",)]
        extra += [f"{k} {v}" for k, v in ct.items() if k in ("Sn_kt",)]
        base = "; ".join(x for x in [r.get("deposit"), r.get("material"), (f"cut-off {r['cutoff']}" if r.get("cutoff") else None)] if x)
        note = (base + ": " if base else "") + (r.get("note") or "") + (" [" + ", ".join(extra) + "]" if extra else "") + f" (p{r.get('page')})"
        row_occ = None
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
        if LI not in done and any(ct.get(k) not in (None, 0, 0.0) for k, _ in LI_NOGRADE):
            ck, cun = next((k, u) for k, u in LI_NOGRADE if ct.get(k) not in (None, 0, 0.0))
            rows.append({"commodity_id": LI, "class": CLS.get(cls, cls), "standard": (r.get("standard") or "")[:30], "eff": r.get("effective_date") or o.get("effective_date"),
                         "t": t, "tu": tu, "grade": None, "gu": None, "cont": ct[ck], "cu": cun, "note": (note.strip() + " [no grade stated]")[:1000], "occ": row_occ})
    facts = []
    for x in o["facts"]:
        v, u = x["value"], x["unit"]
        if v is None: continue
        if re.fullmatch(r"(A|US|C)\$B|EUR B", u): v, u = round(v * 1000, 1), u[:-1] + "M"; x = dict(x, text=x["text"] + " (stated in billions)")
        if f.startswith("Bandeira") and x["type"] == "fs_npv_pretax_8pct": x = dict(x, type="fs_npv_pretax", text=x["text"] + " (discount rate not printed beside this figure)")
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
