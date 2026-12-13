"""Copper build-out ROUND 2 (12 Dec 2026): build copper2_report_spec_20261212.json from helper extractions out_E..H.json
(22 reports: 12 development studies, 10 producer reports). Same rules as copper_report_spec_build_20261212.py.
"""
import json, re
SP = "C:/Users/dean/AppData/Local/Temp/claude/s/115530879137/scratchpad/cu/"
OUT = "C:/Users/dean/claude_lithosurfer/lithosurfer-work/gold_schema/copper2_report_spec_20261212.json"
objs = {o["file"]: o for L in "EFGH" for o in json.load(open(SP + f"out_{L}.json", encoding="utf-8"))}
CU, AU, AG, MO, ZN, PB, CO, NI, PD, PT = 1106, 1116, 1115, 1091, 1109, 1108, 1105, 1107, 1119, 1120
CLS = {"Proved": "Proven", "Proved+Probable": "Proven+Probable", "Total": "Measured+Indicated+Inferred"}
AGG = {"Measured+Indicated", "Total", "Proved+Probable"}
D, P, CM = "DEVELOPMENT", "PRODUCER", "CARE_AND_MAINTENANCE"
ASSIGN = {
 "SulphurSprings_DFS_ASX_20251009.pdf": (784474, "NEW", "NEW:develop", "Sulphur Springs Zinc-Copper Project (Develop Global)", D, ZN),
 "Jervois_FSU_ASX_20250210.pdf": (1094908, "NEW", "NEW:kgl", "Jervois Copper Project (KGL Resources) - Reward, Bellbird, Rockface", D, CU),
 "Lumwana_Expansion_NI43101_20241231.pdf": (1199140, "NEW", 700, "Lumwana Copper Mine and Super Pit Expansion (Barrick)", P, CU),
 "Yellowhead_TR_NI43101_20250710.pdf": (611576, 3486, 583, None, None, CU),
 "Yerington_PFS_NI43101_20250531.pdf": (440030, "NEW", "NEW:lion", "Yerington Copper Project / Mason Valley (Lion Copper)", D, CU),
 "Altar_PEA_NI43101_2025.pdf": (2992, "NEW", "NEW:aldebaran", "Altar Copper-Gold Project (Aldebaran Resources)", D, CU),
 "ElizabethCreek_Scoping_ASX_20260310.pdf": (1096052, "NEW", "NEW:coda", "Elizabeth Creek Copper-Cobalt-Silver Project (Coda Minerals) - Emmie Bluff, MG14, Windabout", D, CU),
 "Kwanika_PEA_NI43101_20230217.pdf": (611582, 3493, 587, None, None, CU),
 "SchaftCreek_PEA_NI43101_20210910.pdf": (549142, 3509, 602, None, None, CU),
 "NorthMet_FS_NI43101_2018.htm": (575672, "NEW", "NEW:newrange", "NorthMet Copper-Nickel-PGE Project (NewRange: PolyMet / Teck)", D, CU),
 "Mantoverde_FS_NI43101_20240701.pdf": (447096, "NEW", 778, "Mantoverde Mine (Capstone Copper)", P, CU),
 "Kansanshi_TR_NI43101_20231231.pdf": (467931, "NEW", 693, "Kansanshi Operations incl. S3 Expansion (First Quantum)", P, CU),
 "CobrePanama_TR_NI43101_2019.pdf": (1276959, "NEW", 693, "Cobre Panama (First Quantum)", CM, CU),
 "CopperMountain_TR_NI43101_20231201.pdf": (611593, 3515, 541, None, None, CU),
 "Constancia_TR_NI43101_20210101.pdf": (1228349, "NEW", 541, "Constancia Mine (Hudbay)", P, CU),
 "PintoValley_TR_NI43101_20210611.pdf": (531562, "NEW", 778, "Pinto Valley Mine (Capstone Copper)", P, CU),
 "Gibraltar_TR_NI43101_202203.pdf": (487329, 3518, 583, None, None, CU),
 "RedChris_TR_NI43101_20210630.pdf": (466661, 3523, 603, None, None, CU),
 "Khoemacau_CPR_20231231.pdf": (1244768, "NEW", 625, "Khoemacau Copper Mine (MMG)", P, CU),
 "Morenci_TRS_SK1300_FY2025.pdf": (551859, "NEW", 689, "Morenci Mine (Freeport-McMoRan)", P, CU),
 "CerroVerde_TRS_SK1300_FY2024.pdf": (366591, "NEW", 689, "Cerro Verde Mine (Freeport-McMoRan)", P, CU),
 "Grasberg_TRS_SK1300_FY2022.pdf": (1225404, "NEW", 689, "Grasberg Minerals District (PT Freeport Indonesia)", P, CU),
}
TELFER = None
NEW_COMPANIES = {
 "develop": ("Develop Global Ltd", "DVP", "ASX"), "kgl": ("KGL Resources Ltd", "KGL", "ASX"), "lion": ("Lion Copper and Gold Corp.", "LEO", "TSXV"),
 "aldebaran": ("Aldebaran Resources Inc.", "ALDE", "TSXV"), "coda": ("Coda Minerals Ltd", "COD", "ASX"),
 "newrange": ("NewRange Copper Nickel LLC (PolyMet / Teck JV)", None, None)}

# per-commodity split: (commodity, grade key, grade unit, [(contained key, unit)])
SPLIT = [(CU, "Cu_pct", "% Cu", [("Cu_kt", "kt Cu"), ("Cu_Mlb", "Mlb Cu"), ("Cu_Blb", "Blb Cu"), ("Cu_Mt", "Mt Cu")]),
         (AU, "Au_gpt", "g/t Au", [("Au_koz", "koz Au"), ("Au_Moz", "Moz Au")]),
         (AG, "Ag_gpt", "g/t Ag", [("Ag_Moz", "Moz Ag"), ("Ag_koz", "koz Ag")]),
         (MO, "Mo_ppm", "ppm Mo", [("Mo_kt", "kt Mo"), ("Mo_Mlb", "Mlb Mo")]),
         (MO, "Mo_pct", "% Mo", [("Mo_kt", "kt Mo"), ("Mo_Mlb", "Mlb Mo")]),
         (ZN, "Zn_pct", "% Zn", [("Zn_kt", "kt Zn")]), (PB, "Pb_pct", "% Pb", [("Pb_kt", "kt Pb")]), (CO, "Co_pct", "% Co", [("Co_t", "t Co")]),
         (CO, "Co_ppm", "ppm Co", []), (NI, "Ni_pct", "% Ni", [("Ni_kt", "kt Ni"), ("Ni_Mlb", "Mlb Ni")]), (PT, "Pt_gpt", "g/t Pt", []), (PD, "Pd_gpt", "g/t Pd", [])]
TOTAL = re.compile(r"total|consolidated|all deposits|project", re.I)


def key(r):
    return ((r.get("deposit") or "").lower(), (r.get("material") or "").lower())


out = []
for f, o in objs.items():
    occ, prj, comp, pname, pstat, pcom = ASSIGN[f]
    res = o["resources"]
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
