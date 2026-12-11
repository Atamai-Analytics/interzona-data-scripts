import json, sys
SP = "C:/Users/dean/AppData/Local/Temp/claude/s/067885485968/scratchpad/ree/"
OUT = "C:/Users/dean/claude_lithosurfer/lithosurfer-work/gold_schema/ree_report_spec_20261211.json"
objs = {o["file"]: o for L in "ABC" for o in json.load(open(SP + f"out_{L}.json", encoding="utf-8"))}
REE, HMS = 1123, 972
CLS = {"Proved": "Proven", "Proved+Probable": "Proven+Probable", "Total": "Measured+Indicated+Inferred"}
# project assignment: occurrence (int or NEW:<key>), project (int or NEW), company (int or NEW:<key>), project name, status
ASSIGN = {
 "Phalaborwa_PFS_RNS_20261208.html": (3820, "NEW", "NEW:rainbow", "Phalaborwa Rare Earths Project (Rainbow Rare Earths)", "DEVELOPMENT"),
 "HalleckCreek_PFS_20261119.pdf": ("NEW:halleck", "NEW", "NEW:arr", "Halleck Creek / Cowboy State Mine (American Rare Earths)", "DEVELOPMENT"),
 "Goschen_DFS_20260921.pdf": (1095170, 735, 312, None, None),
 "Colossus_DFS_20260820.pdf": (3814, "NEW", "NEW:viridis", "Colossus Rare Earths Project (Viridis Mining and Minerals)", "DEVELOPMENT"),
 "ElkCreek_FS_NI43101_2026.pdf": (3826, 35, 23, None, None),
 "Caldeira_DFS_20260731.pdf": (3813, "NEW", "NEW:meteoric", "Caldeira Rare Earths Project (Meteoric Resources)", "DEVELOPMENT"),
 "Caldeira_OreReserve_2026.pdf": (3813, "SAME:Caldeira_DFS_20260731.pdf", "NEW:meteoric", None, None),
 "Yangibana_DFS_revised_20260713.pdf": (783484, 739, 452, None, None),
 "Koppamurra_PFS_20260625.pdf": (3808, 736, 313, None, None),
 "Ashram_PEA_202606.pdf": (595563, 3296, 481, None, None),
 "Nolans_FID_20260521.pdf": (3799, 34, 14, None, None),
 "Nolans_Clarification_20260617.pdf": (3799, 34, 14, None, None),
 "Donald_Ph1_BFS_20260331.pdf": (1094911, 136, 309, None, None),
 "BrownsRange_DFS_20250915.pdf": (813055, 732, 308, None, None),
 "Dubbo_Scoping_20250711.pdf": (3809, 733, 310, None, None),
 "Nechalacho_Scoping_20250728.pdf": (3816, 3540, 620, None, None),
 "Tanbreez_PEA_20250331.pdf": (3744, "NEW", "NEW:crml", "Tanbreez Rare Earth Project (Critical Metals Corp)", "EXPLORATION"),
 "Kangankunde_FS_20240630.pdf": (3804, "NEW", "NEW:lindian", "Kangankunde Rare Earths Project (Lindian Resources)", "DEVELOPMENT"),
 "Makuutu_DFS_20230319.pdf": ("NEW:makuutu", "NEW", "NEW:ionic", "Makuutu Rare Earths Project (Ionic Rare Earths / Rwenzori Rare Metals)", "DEVELOPMENT"),
 "Araxa_MRE_20260810.pdf": (3812, "NEW", "NEW:stgeorge", "Araxa Rare Earths-Niobium Project (St George Mining)", "EXPLORATION"),
}
NEW_COMPANIES = {"rainbow": ("Rainbow Rare Earths Ltd", "RBW", "LSE"), "arr": ("American Rare Earths Ltd", "ARR", "ASX"), "viridis": ("Viridis Mining and Minerals Ltd", "VMM", "ASX"),
  "meteoric": ("Meteoric Resources NL", "MEI", "ASX"), "crml": ("Critical Metals Corp", "CRML", "NASDAQ"), "lindian": ("Lindian Resources Ltd", "LIN", "ASX"),
  "ionic": ("Ionic Rare Earths Ltd", "IXR", "ASX"), "stgeorge": ("St George Mining Ltd", "SGQ", "ASX")}
NEW_OCC = {"halleck": ("Halleck Creek / Cowboy State Mine (American Rare Earths)", 41.65, -105.72, "REGIONAL",
                      "ADDED 2026-12-11 from the American Rare Earths Halleck Creek PFS (ASX 19 Nov 2026). Allanite-bearing granite REE deposit (Cowboy State Mine, Red Mountain, Trail Creek), Laramie Range, Albany County, Wyoming. POSITION IS APPROXIMATE (REGIONAL): Albany County, the report gives no coordinates."),
           "makuutu": ("Makuutu Rare Earths Project (Ionic Rare Earths)", 0.53, 33.65, "REGIONAL",
                      "ADDED 2026-12-11 from the Ionic Rare Earths Makuutu Stage 1 DFS (ASX Mar 2023). Ionic-adsorption clay REE deposit about 120 km east of Kampala, eastern Uganda; owner Rwenzori Rare Metals (IonicRE 51%%). POSITION IS APPROXIMATE (REGIONAL): the report gives no coordinates.")}
PHAL = [("Measured", 16.0, 0.45), ("Indicated", 15.2, 0.43), ("Inferred", 3.8, 0.41)]
out = []
for f, o in objs.items():
    occ, prj, comp, pname, pstat = ASSIGN[f]
    rows, facts = [], []
    for r in o["resources"]:
        cls = r["class"]; dep = r.get("deposit"); gu = r["grade_unit"]; cu = r.get("contained_unit")
        drop = False
        if f == "Caldeira_OreReserve_2026.pdf": drop = True                       # superseded by the DFS reserve (151.1 Mt)
        if cls == "Measured+Indicated": drop = True
        if cls == "Total" and f not in ("Goschen_DFS_20260921.pdf",): drop = True
        if cls == "Proved+Probable" and (f.startswith("ElkCreek") or (f.startswith("Donald") and dep)): drop = True
        if f.startswith("Makuutu") and dep and "Stage 1" not in dep: drop = True
        if f.startswith("Araxa") and dep and "additional" in dep: drop = True
        if f.startswith("BrownsRange") and cls == "Probable" and dep is None: drop = True
        if f.startswith("Phalaborwa"): drop = True
        if drop: continue
        cid = HMS if ("HM" in gu) else REE
        tu = "M short tons" if f.startswith("ElkCreek") else "Mt"
        if f.startswith("ElkCreek") and cu: cu = "t TREO (payable)"
        if gu == "% TREO+Y2O3 (in situ)": gu = "% TREO+Y2O3"
        note = (r.get("note") or "")
        if dep: note = f"{dep}: " + note
        if f.startswith("ElkCreek"): note += " Tonnage in millions of SHORT tons (report note 6 says metric, but p192 gives Measured 19.7 Mtonnes = 21.7 Mtons and the cut-off is per short ton)."
        if f.startswith("Donald") and cls == "Proved+Probable": note += " Project reserve 810 Mt incl. 293 Mt on MIN5532 (Phase 1); not split Proven/Probable."
        if f.startswith("Goschen") and cls == "Total": note += " Project-total REE content (in situ TREO+Y2O3); the area rows are heavy-mineral (THM) grades."
        rows.append({"commodity_id": cid, "class": CLS.get(cls, cls), "standard": r.get("standard"), "eff": r.get("effective_date"), "t": r["Mt"], "tu": tu,
                     "grade": r["grade"], "gu": gu, "cont": r.get("contained"), "cu": cu, "note": (note + f" (p{r.get('page')})").strip()[:1000]})
    if f.startswith("Phalaborwa"):
        for cls, t, gr in PHAL:
            rows.append({"commodity_id": REE, "class": cls, "standard": "JORC 2012", "eff": None, "t": t, "tu": "Mt", "grade": gr, "gu": "% TREO", "cont": None, "cu": None,
                         "note": "Phosphogypsum stacks A and B (+ rubble), Phalaborwa; resource table image in the RNS (Table 5)"})
        for cls, t, gr, ct in [("Proven", 15.76, 0.446, 70.230), ("Probable", 14.47, 0.424, 61.374)]:
            rows.append({"commodity_id": REE, "class": cls, "standard": "JORC 2012", "eff": None, "t": t, "tu": "Mt", "grade": gr, "gu": "% TREO", "cont": ct, "cu": "kt TREO",
                         "note": "Maiden reserve, stacks A and B; total 30.23 Mt at 0.435% TREO, 38.2 kt NdPr; reserve table image in the RNS (Table 6)"})
    for x in o["facts"]:
        if f == "Caldeira_OreReserve_2026.pdf": continue
        v, u = x["value"], x["unit"]
        if f.startswith("Nechalacho") and x["type"] == "fs_payback" and "month" in u: v, u = round(v / 12, 2), "years"; x["text"] += " (39 months)"
        facts.append({"type": x["type"], "value": v, "unit": u[:30], "text": x["text"]})
    out.append({"file": f, "project": o["project"], "company": o["company"], "title": o["title"], "dtype": o["document_type"][:50], "pdate": o["pdate"],
                "pages": o["pages"], "occ": occ, "prj": prj, "comp": comp, "pname": pname, "pstat": pstat, "rows": rows, "facts": facts, "flags": o.get("flags", [])})
for o in out:
    for r in o["rows"]:
        for k, n in (("gu", 20), ("cu", 20), ("class", 30), ("standard", 30), ("tu", 20)):
            assert len(r[k] or "") <= n, (o["file"], k, r[k])
json.dump({"companies": NEW_COMPANIES, "occurrences": NEW_OCC, "docs": out}, open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print("docs", len(out), "rows", sum(len(o["rows"]) for o in out), "facts", sum(len(o["facts"]) for o in out))
for o in out: print(f"{o['file'][:34]:34s} rows {len(o['rows']):3d} facts {len(o['facts']):3d} occ {o['occ']} prj {o['prj']}")
