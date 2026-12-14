"""Lead build-out (14 Dec 2026, from the zinc builder): build lead_report_spec_20261214.json from helper extractions out_A..C.json
(9 user-approved files in D:/CriticalMineralsDB/Documents/RAG/Ingest/lead_20261214, source URLs in _source_urls.txt there).
Rows ONE PER COMMODITY (Pb, Zn, Ag, Cu, Au) for the same tonnage. Multi-mine files (Glencore, Aurelia, Hecla 10-K, HZL) give one document per
mine: key = file#<first word of project>. Producing operations' period figures go into the document text, never into fs_ facts.
"""

import json, re
from project_notes_lib import check_notes
# ---- EDIT: paths, commodity ids, assignments, new companies / occurrences, notes ----
SP = "C:/Users/dean/AppData/Local/Temp/claude/s/115530879137/scratchpad/pb/"
OUT = "C:/Users/dean/claude_lithosurfer/lithosurfer-work/gold_schema/lead_report_spec_20261214.json"
_all = [o for L in "ABC" for o in json.load(open(SP + f"out_{L}.json", encoding="utf-8"))]
_n = {}
for o in _all: _n[o["file"]] = _n.get(o["file"], 0) + 1
objs = {(o["file"] + ("#" + o["project"].split()[0] if _n[o["file"]] > 1 else "")): o for o in _all}
ZN, PB, AG, CU, AU, GE, IN, MN = 1109, 1108, 1115, 1106, 1116, 1145, 1087, None
CLS = {"Proved": "Proven", "Proven": "Proven", "Proved+Probable": "Proven+Probable", "Total": "Measured+Indicated+Inferred"}
AGG = {"Measured+Indicated", "Total", "Proved+Probable"}
D, P = "DEVELOPMENT", "PRODUCER"
ASSIGN = {   # key: (occurrence, project, company, new project name, status, primary commodity)
 "Cannington_South32_AR2026_20260827.pdf": (1095242, 82, 21, None, None, PB),
 "Glencore_RR_20251231.pdf#McArthur": (1096016, 52, 29, None, None, ZN),
 "Glencore_RR_20251231.pdf#Mount": (1095955, "NEW", 29, "Mount Isa Zinc-Lead (George Fisher, Lady Loretta; Glencore, Queensland)", P, ZN),
 "Federation_Aurelia_AR2026.pdf#Federation": (1276454, "NEW", "NEW:aurelia", "Federation Zinc-Lead-Gold Mine (Aurelia Metals, NSW)", P, ZN),
 "Federation_Aurelia_AR2026.pdf#Peak": (1095532, "NEW", "NEW:aurelia", "Peak Mines (Aurelia Metals, Cobar NSW)", P, AU),
 "LuckyFriday_Hecla_TRS_20220221.htm": (530736, "NEW", 619, "Lucky Friday Silver-Lead Mine (Hecla, Idaho)", P, AG),
 "Hecla_10K_FY2025.htm#Lucky": (530736, "SAME:LuckyFriday_Hecla_TRS_20220221.htm", 619, None, None, AG),
 "GreensCreek_Hecla_TRS_20220221.htm": (428299, "NEW", 619, "Greens Creek Silver-Zinc-Lead Mine (Hecla, Alaska)", P, AG),
 "Hecla_10K_FY2025.htm#Greens": (428299, "SAME:GreensCreek_Hecla_TRS_20220221.htm", 619, None, None, AG),
 "Galena_Americas_NI43101_20260514.pdf": (375699, "NEW", "NEW:americas", "Galena Complex Silver-Lead-Copper Mine (Americas Gold and Silver, Idaho)", P, AG),
 "Woodlawn_Develop_RestartStudy_20240403.pdf": (1095212, "NEW", 801, "Woodlawn Copper-Zinc Mine (Develop Global, NSW)", P, ZN),
 "HZL_IntegratedAR_FY2026.pdf#Rampura": (1224543, "NEW", "NEW:hzl", "Rampura Agucha Zinc-Lead Mine (Hindustan Zinc, Rajasthan)", P, ZN),
 "HZL_IntegratedAR_FY2026.pdf#Kayad": (1223542, "NEW", "NEW:hzl", "Kayad Zinc-Lead Mine (Hindustan Zinc, Rajasthan)", P, ZN),
 "HZL_IntegratedAR_FY2026.pdf#Sindesar": (1224682, "NEW", "NEW:hzl", "Sindesar Khurd Zinc-Lead-Silver Mine (Hindustan Zinc, Rajasthan)", P, ZN),
 "HZL_IntegratedAR_FY2026.pdf#Bamnia": (1226939, "NEW", "NEW:hzl", "Bamnia Kalan Zinc-Lead Project (Hindustan Zinc, Rajasthan)", D, ZN),
 "HZL_IntegratedAR_FY2026.pdf#Rajpura": (569915, "NEW", "NEW:hzl", "Rajpura Dariba Zinc-Lead Mine (Hindustan Zinc, Rajasthan)", P, ZN),
 "HZL_IntegratedAR_FY2026.pdf#Zawar": (370546, "NEW", "NEW:hzl", "Zawar Zinc-Lead Mines (Hindustan Zinc, Rajasthan)", P, ZN),
}
DEPOCC = [(re.compile(r"(?i)lady loretta"), 1096112)]
SKIP = set()
SUPERSEDED = {"LuckyFriday_Hecla_TRS_20220221.htm", "GreensCreek_Hecla_TRS_20220221.htm"}   # rows replaced by the FY2025 10-K (31 Dec 2025); facts kept
RESONLY = set()
TAXLESS = set()
DROPDEP = re.compile(r"(?i)bodies total|^total\b")
NOTES = {
 "Federation_Aurelia_AR2026.pdf#Federation": [{"kind": "caution", "note": "Aurelia's 2026 annual report prints the Federation Ore Reserve as Proved 0.5 Mt + Probable 3.1 Mt but a total of 1.8 Mt (the group total supports 1.8 Mt); only the Proved row is stored - quote the 1.8 Mt total and say the Probable figure is misprinted."}],
 "HZL_IntegratedAR_FY2026.pdf#Rampura": [{"kind": "caution", "note": "The Rampura Agucha Inferred resource row in the FY2026 report reads 0.1% Zn and 4.9% Pb, which looks transposed; it is not stored - do not quote it."}],
 "Woodlawn_Develop_RestartStudy_20240403.pdf": [{"kind": "study_status", "note": "Develop restarted Woodlawn and reported steady-state production around April 2026; the April 2024 restart study economics pre-date operations."}],
 "Hecla_10K_FY2025.htm#Lucky": [{"kind": "superseded", "note": "Lucky Friday's reserves and resources: quote the 31 December 2025 figures from Hecla's FY2025 10-K; the February 2022 technical report summary (31 Dec 2021) is the latest study and its NPV is historical."}],
 "Hecla_10K_FY2025.htm#Greens": [{"kind": "superseded", "note": "Greens Creek's reserves and resources: quote the 31 December 2025 figures from Hecla's FY2025 10-K; the February 2022 technical report summary (31 Dec 2021) is the latest study and its NPV is historical."}],
}
NEW_COMPANIES = {"aurelia": ("Aurelia Metals Limited", "AMI", "ASX", ZN), "americas": ("Americas Gold and Silver Corporation", "USA", "TSX/NYSE American", AG),
                 "hzl": ("Hindustan Zinc Limited", "HINDZINC", "NSE/BSE", ZN)}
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
    if f == "Federation_Aurelia_AR2026.pdf#Federation": res = [r for r in res if r["class"] not in ("Probable", "Proved+Probable")]   # misprinted Probable 3.1 Mt
    if f == "HZL_IntegratedAR_FY2026.pdf#Rampura": res = [r for r in res if r["class"] != "Inferred"]   # transposed Zn/Pb grades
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
        if cls in AGG and not realdep(r) and any(x["class"] in {"Measured+Indicated": {"Measured", "Indicated"}, "Proved+Probable": {"Proved", "Proven", "Probable"}, "Total": {"Measured", "Indicated", "Inferred", "Measured+Indicated"}}[cls] for x in res): continue   # aggregate total of its own class rows
        if not r.get("material") and r.get("deposit") and any(x is not r and x["class"] == cls and x.get("deposit") == r["deposit"] and x.get("material") for x in res): continue   # deposit total of material-split rows
        if has_dep.get(cls) and not realdep(r) and not (r.get("deposit") and PERIOD.search(r["deposit"])): continue   # project totals duplicate the deposit rows
        if cls == "Proved+Probable" and {"Proved", "Probable"} <= {x["class"] for x in res} | ({"Proved"} if any(x["class"] == "Proven" for x in res) else set()): continue   # P+P beside separate Proven/Probable rows
        if cls in AGG and any(x["class"] in {"Measured+Indicated": {"Measured", "Indicated"}, "Proved+Probable": {"Proved", "Proven", "Probable"}, "Total": {"Measured", "Indicated", "Inferred", "Measured+Indicated"}}[cls] and (x.get("deposit") or "").lower() == (r.get("deposit") or "").lower() for x in res): continue   # aggregate of class rows (material label may differ)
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
        if re.fullmatch(r"(A|US|C)\$B|EUR B", u): v, u = round(v * 1000, 1), u[:-1] + "M"; x = dict(x, text=x["text"] + " (stated in billions)")
        if x["type"] == "fs_payback" and "month" in u: v, u = round(v / 12, 2), "years"; x["text"] += " (stated in months)"
        if f in TAXLESS and x["type"].startswith(("fs_npv_posttax", "fs_irr_posttax")):
            x = dict(x, type=x["type"].replace("_posttax", ""), text=x["text"] + " (tax basis not stated in the release)")
        facts.append({"type": x["type"], "value": v, "unit": u[:30], "text": x["text"]})
    out.append({"file": f.split("#")[0], "key": f, "project": o["project"], "company": o["company"], "title": (o["title"] if "#" not in f or o["project"].split(" (")[0].lower() in o["title"].lower() else o["title"].replace(" - ", " - " + o["project"].split(" (")[0] + ": ", 1)), "dtype": o["document_type"][:50], "pdate": o["pdate"],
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
