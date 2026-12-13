"""Copper build-out: Black Butte (12 Dec 2026, user-downloaded files): build copper_bb_report_spec_20261212.json from out_I.json (PFS) plus a
hand-written entry for the 26 Oct 2026 strategic-review release (text only). Same rules as copper2_report_spec_build_20261212.py.
"""
import json, re
SP = "C:/Users/dean/AppData/Local/Temp/claude/s/115530879137/scratchpad/cu/"
OUT = "C:/Users/dean/claude_lithosurfer/lithosurfer-work/gold_schema/copper_bb_report_spec_20261212.json"
objs = {o["file"]: o for o in json.load(open(SP + "out_I.json", encoding="utf-8"))}
objs["SandfireAmerica_StrategicReview_20261026.pdf"] = {"file": "SandfireAmerica_StrategicReview_20261026.pdf", "project": "Black Butte", "company": "Sandfire Resources America (TSXV: SFR)",
  "title": "Sandfire Resources America - Announces Strategic Review (possible sale of the company; news release, 26 Oct 2026)",
  "document_type": "News release (strategic review)", "pdate": "2026-10-26", "pages": [[1, 2]], "resources": [], "facts": [], "flags": []}
CU, AU, AG, MO, ZN, PB, CO, NI, PD, PT = 1106, 1116, 1115, 1091, 1109, 1108, 1105, 1107, 1119, 1120
CLS = {"Proved": "Proven", "Proved+Probable": "Proven+Probable", "Total": "Measured+Indicated+Inferred"}
AGG = {"Measured+Indicated", "Total", "Proved+Probable"}
D, P, CM = "DEVELOPMENT", "PRODUCER", "CARE_AND_MAINTENANCE"
ASSIGN = {
 "BlackButte_PFS_NI43101_20260728.pdf": (578208, "NEW", "NEW:sfra", "Black Butte Copper Project - Johnny Lee and Lowry (Sandfire Resources America)", D, CU),
 "SandfireAmerica_StrategicReview_20261026.pdf": (578208, "SAME:BlackButte_PFS_NI43101_20260728.pdf", "NEW:sfra", None, None, CU),
}
TELFER = None
NEW_COMPANIES = {"sfra": ("Sandfire Resources America Inc. (majority-owned by Sandfire Resources Ltd)", "SFR", "TSXV")}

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
