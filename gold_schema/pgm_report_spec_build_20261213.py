"""PGM build-out (13 Dec 2026): build pgm_report_spec_20261213.json from helper extractions out_H..O.json
(19 user-approved files in D:/CriticalMineralsDB/Documents/RAG/Ingest/pgm_20261213; SEC exhibits read via txt/<name>.txt).
Same rules as lithium_report_spec_build_20261213.py. PGM rows use the report's basket (4E/6E/3E/2E) under commodity PGE; reports
without a basket get separate Pd and Pt rows; Ni/Cu/Co rows only for Ni-Cu-PGM projects (NICU); chrome (Cr2O3) as separate rows.
"""
import json, re
SP = "C:/Users/dean/AppData/Local/Temp/claude/s/115530879137/scratchpad/pgm/"
OUT = "C:/Users/dean/claude_lithosurfer/lithosurfer-work/gold_schema/pgm_report_spec_20261213.json"
objs = {o["file"]: o for L in "HIJKLMNO" for o in json.load(open(SP + f"out_{L}.json", encoding="utf-8"))}
CU, NI, CO, PD, PT, PGE, CR = 1106, 1107, 1105, 1119, 1120, 1126, 1110
CLS = {"Proved": "Proven", "Proven": "Proven", "Proved+Probable": "Proven+Probable", "Total": "Measured+Indicated+Inferred"}
AGG = {"Measured+Indicated", "Total", "Proved+Probable"}
D, P, CM = "DEVELOPMENT", "PRODUCER", "CARE_AND_MAINTENANCE"
ASSIGN = {   # file: (occurrence, project, company, new project name, status, primary commodity)
 "Platreef_IDP25_NI43101_20250329.pdf": (402590, "NEW", 694, "Platreef PGM-Ni-Cu Mine (Ivanhoe Mines / Ivanplats, South Africa)", P, PGE),
 "Platreef_Release_20250218.pdf": (402590, "SAME:Platreef_IDP25_NI43101_20250329.pdf", 694, None, None, PGE),
 "Waterberg_DFSupdate_NI43101_20241009.pdf": (1200178, "NEW", "NEW:ptm", "Waterberg PGM Project (Platinum Group Metals Ltd / Implats / HJ Platinum, South Africa)", D, PGE),
 "Marikana_TRS_SEC_20251231.htm": (530716, "NEW", 33, "Marikana PGM Operation (Sibanye-Stillwater, ex-Lonmin; incl. K4 and E4 projects)", P, PGE),
 "Rustenburg_TRS_SEC_20251231.htm": (376566, "NEW", 33, "Rustenburg PGM Operation incl. former Kroondal (Sibanye-Stillwater)", P, PGE),
 "StillwaterEB_TRS_SEC_20241231.htm": (542180, "NEW", 33, "Stillwater and East Boulder PGM Mines (Sibanye-Stillwater, Montana)", P, PGE),
 "PPMSedibelo_TRS_SEC_20211231.htm": (1199768, "NEW", "NEW:sedibelo", "PPM-Sedibelo-Magazynskraal PGM Project (Sedibelo Resources; mining suspended Dec 2023)", CM, PGE),
 "Bokoni_DFS_SENS_20260723.pdf": (1198843, "NEW", "NEW:arm", "Bokoni Platinum Mine (African Rainbow Minerals; restart approved Jul 2026)", D, PGE),
 "TharisaUG_DFSpresentation_20251003.pdf": (1198985, "NEW", "NEW:tharisa", "Tharisa PGM-Chrome Mine incl. underground transition (Tharisa plc)", P, PGE),
 "Bengwenyama_PFSupdate_ASX_20261013.pdf": ("NEW:bengwenyama", "NEW", "NEW:spd", "Bengwenyama PGM Project (Southern Palladium, Eastern Limb)", D, PGE),
 "Volspruit_CPR_Scoping_20240816.pdf": (576334, "NEW", "NEW:sylvania", "Volspruit PGM Project (Sylvania Platinum, Northern Limb)", D, PGE),
 "Bakubung_CPR_20210601.pdf": (1199299, "NEW", "NEW:wesizwe", "Bakubung Platinum Mine (Wesizwe Platinum)", D, PGE),
 "Karo_CPR_Tharisa_20250409.pdf": ("NEW:karo", "NEW", "NEW:tharisa", "Karo Platinum Project (Tharisa / Karo Mining Holdings, Zimbabwe)", D, PGE),
 "SamapleuGrata_PEA_NI43101_20240321.pdf": (1200026, "NEW", "NEW:sama", "Samapleu-Grata Ni-Cu-PGM Project (Sama Resources / Ivanhoe Electric, Cote d'Ivoire)", D, NI),
 "Gonneville_PFS_ASX_20251208.pdf": (817903, 731, 307, None, None, PGE),
 "ThunderBayNorth_PEA_NI43101_20251121.pdf": (611522, 3383, 529, None, None, PGE),
 "RiverValley_PEA_NI43101_20230811.pdf": (611512, 3368, 518, None, None, PGE),
 "NickelShaw_PFS_NI43101_20231006.pdf": (1270872, 3537, 618, None, None, NI),
 "CreanHill_PEA_NI43101_20241101.pdf": (1423331, 3371, 520, None, None, NI),
}
SKIP = set()
SUPERSEDED = {"Platreef_Release_20250218.pdf"}   # its rows repeat the IDP25 report; facts kept
TAXLESS = set()
NICU = {"Platreef_IDP25_NI43101_20250329.pdf", "SamapleuGrata_PEA_NI43101_20240321.pdf", "Gonneville_PFS_ASX_20251208.pdf", "ThunderBayNorth_PEA_NI43101_20251121.pdf",
        "RiverValley_PEA_NI43101_20230811.pdf", "NickelShaw_PFS_NI43101_20231006.pdf", "CreanHill_PEA_NI43101_20241101.pdf"}
NEW_COMPANIES = {"ptm": ("Platinum Group Metals Ltd", "PTM", "TSX/NYSE American"), "sedibelo": ("Sedibelo Resources Ltd", None, "unlisted"),
                 "arm": ("African Rainbow Minerals Ltd", "ARI", "JSE"), "tharisa": ("Tharisa plc", "THA", "JSE/LSE"),
                 "spd": ("Southern Palladium Ltd", "SPD", "ASX/JSE"), "sylvania": ("Sylvania Platinum Ltd", "SLP", "AIM"),
                 "wesizwe": ("Wesizwe Platinum Ltd", "WEZ", "JSE"), "sama": ("Sama Resources Inc.", "SME", "TSXV")}
NEW_OCC = {"karo": ("Karo Platinum PGE deposit, Great Dyke (Selous / Darwendale)", -18.285, 30.423, None, "Zimbabwe", "project centre 30 25 23 E, 18 17 07 S from the Karo CPR s3", PGE),
           "bengwenyama": ("Bengwenyama PGM deposit, Eastern Limb (Southern Palladium)", -24.73, 30.2, "REGIONAL", "South Africa", "Eastern Limb near Burgersfort - approximate", PGE)}

TOTAL = re.compile(r"^\s*(project |grand |overall )?total\b|consolidated|all deposits|all areas|^project$|whole project", re.I)   # "E4 UG2 project" is a deposit, not a total
# per-commodity split: (commodity, grade key, grade unit fn, [(contained key, unit)])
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
        if t is None: tu = None
        g, ct = r.get("grades") or {}, r.get("contained") or {}
        extra = []
        base = "; ".join(x for x in [r.get("deposit"), r.get("material"), (f"cut-off {r['cutoff']}" if r.get("cutoff") else None)] if x)
        note = (base + ": " if base else "") + (r.get("note") or "") + (" [" + ", ".join(extra) + "]" if extra else "") + f" (p{r.get('page')})"
        row_occ = None
        g2 = dict(g); bb = g.get("PGM_basis") or "PGM"
        specs = []
        if g.get("PGM_gpt") is not None:
            specs.append((PGE, g["PGM_gpt"], "g/t " + bb, [("PGM_Moz", "Moz " + bb), ("PGM_koz", "koz " + bb)]))
        else:
            if g.get("Pd_gpt") is not None: specs.append((PD, g["Pd_gpt"], "g/t Pd", [("Pd_Moz", "Moz Pd"), ("Pd_koz", "koz Pd")]))
            if g.get("Pt_gpt") is not None: specs.append((PT, g["Pt_gpt"], "g/t Pt", [("Pt_Moz", "Moz Pt"), ("Pt_koz", "koz Pt")]))
        if f in NICU or not specs:
            for cid, gk, gu, cks in ((NI, "Ni_pct", "% Ni", [("Ni_kt", "kt Ni"), ("Ni_Mlb", "Mlb Ni")]), (CU, "Cu_pct", "% Cu", [("Cu_kt", "kt Cu"), ("Cu_Mlb", "Mlb Cu")]),
                                     (CO, "Co_pct", "% Co", [("Co_kt", "kt Co"), ("Co_Mlb", "Mlb Co")])):
                if g.get(gk) is not None and (f in NICU or cid != NI or not g.get("Cr2O3_pct")): specs.append((cid, g[gk], gu, cks))
        if g.get("Cr2O3_pct") is not None: specs.append((CR, g["Cr2O3_pct"], "% Cr2O3", [("Cr2O3_kt", "kt Cr2O3"), ("Cr2O3_Mt", "Mt Cr2O3")]))
        if f not in NICU and specs and specs[0][0] in (PGE, PD, PT):
            specs = [x for x in specs if x[0] not in (NI, CU, CO)]
        used = {x[2] for x in specs}
        ex = [f"{k} {v}" for k, v in g.items() if v is not None and k not in ("PGM_gpt", "PGM_basis") and not any(k.split("_")[0] in u for u in used)]
        ex += [f"{k} {v}" for k, v in ct.items() if v is not None and not any(k.split("_")[0] in u for u in used)]
        note2 = (note[:-len(f" (p{r.get('page')})")] + (" [" + ", ".join(ex) + "]" if ex else "") + f" (p{r.get('page')})").strip()
        for cid, gv, gu, cks in specs:
            cont, cu = None, None
            for ck, cun in cks:
                if ct.get(ck) not in (None, 0, 0.0): cont, cu = ct[ck], cun; break
            rows.append({"commodity_id": cid, "class": CLS.get(cls, cls), "standard": (r.get("standard") or "")[:30], "eff": r.get("effective_date") or o.get("effective_date"),
                         "t": t, "tu": tu, "grade": gv, "gu": gu, "cont": cont, "cu": cu, "note": note2[:1000], "occ": row_occ})
    facts = []
    for x in o["facts"]:
        v, u = x["value"], x["unit"]
        if v is None or u == "LoM end year": continue   # Sibanye TRS give a life-of-mine end year, not a duration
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
