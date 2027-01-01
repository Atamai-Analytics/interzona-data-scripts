"""Uranium build-out (31 Dec 2026): build uranium_report_spec_20261231.json from helper extractions out_A..D.json (21 user-approved documents in
D:/CriticalMineralsDB/Documents/RAG/Ingest/uranium_20261231). Library text = our own-words summary, not copied pages.
One fact per fact type and document (the headline case): other cases, shares and sensitivities are folded into that fact's text, because
core.v_project_latest_study picks IRR and capex without an order. Left out on purpose: calendar-year paybacks (Cameco), the Pinyon Plain IRRs
(not annual), the Dasa after-tax IRR (report contradicts itself: 38.4% / 57.0%), Etango FID facts (kept as a note so the DFS stays 'latest study').
"""
import json, re, sys
SP = sys.argv[1]
OUT = "uranium_report_spec_20261231.json"
objs = {o["file"]: o for L in "ABCD" for o in json.load(open(f"{SP}/out_{L}.json", encoding="utf-8"))}
D, P, E = "DEVELOPMENT", "PRODUCER", "EXPLORATION"
ASSIGN = {  # file: (occurrence, project, company, new project name, status)
 "McArthurRiver_TR_NI43101_20260930.pdf": (607267, 1, 26, None, None),
 "CigarLake_TR_NI43101_20240322.pdf": (606688, 3, 26, None, None),
 "Inkai_TR_NI43101_20241112.pdf": (1274177, 4, 30, None, None),
 "RookI_CostUpdate_20240801.htm": (611558, 3446, 559, None, None),
 "WheelerRiver_CapexUpdate_20260102.pdf": (609444, 3443, 553, None, None),
 "PLS_EngineeringReview_ASX_20250828.pdf": (609446, 3448, 16, None, None),
 "Roughrider_IA_SK1300_20241105.pdf": (607482, 3438, 550, None, None),
 "Midwest_PEA_Release_20250806.htm": (606566, 3439, 554, None, None),
 "PinyonPlain_PFS_amended_20240306.htm": (578558, 129, 11, None, None),
 "RocaHonda_TR_2022.htm": (1274457, 132, 11, None, None),
 "LostCreek_TRS_20251231.htm": (575214, "NEW", "NEW:urenergy", "Lost Creek ISR Uranium Mine (Ur-Energy, Wyoming)", P),
 "Westmoreland_PEA_ASX_20260723.pdf": (1094847, 4207, "NEW:laramide", None, None),
 "Samphire_Scoping_ASX_20231214.pdf": (1095491, 4209, "NEW:alligator", None, None),
 "Honeymoon_AnnualReport_ASX_20260827.pdf": (1096051, 4211, 19, None, None),
 "Etango_DFS_ASX_20221206.pdf": (1199476, "NEW", "NEW:bannerman", "Etango Uranium Project (Bannerman Energy, Namibia)", D),
 "Etango_FID_ASX_20261023.pdf": (1199476, "SAME:Etango_DFS_ASX_20221206.pdf", "NEW:bannerman", None, None),
 "Dasa_FS_NI43101_amended_20260113.pdf": (1199436, "NEW", "NEW:globalatomic", "Dasa Uranium Project (Global Atomic, Niger)", D),
 "Letlhakane_Scoping_ASX_202503.pdf": (1199728, "NEW", 17, "Letlhakane Uranium Project (Lotus Resources, Botswana)", E),
 "Kayelekera_Restart_ASX_202410.pdf": (1199642, "NEW", 17, "Kayelekera Uranium Mine (Lotus Resources, Malawi)", P),
 "Tumas_CorporateUpdate_20250520.pdf": (1274058, "NEW", 20, "Tumas Uranium Project (Deep Yellow, Namibia)", D),
 "Tumas_DFSReview_20231212.pdf": (1274058, "SAME:Tumas_CorporateUpdate_20250520.pdf", 20, None, None),
}
DEPOCC = [(re.compile("(?i)^livingstonia"), 1199738), (re.compile("(?i)^gould"), 1095974)]   # separate deposits -> their own site
COMPANIES = {  # name, short, ticker, exchange, hq jurisdiction, type
 "laramide": ("Laramide Resources Ltd.", "Laramide", "LAM", "TSX / ASX", 796, "Explorer/Developer"),
 "isoenergy": ("IsoEnergy Ltd.", "IsoEnergy", "ISO", "TSX", 796, "Explorer/Developer"),
 "alligator": ("Alligator Energy Ltd", "Alligator Energy", "AGE", "ASX", 771, "Explorer/Developer"),
 "bannerman": ("Bannerman Energy Ltd", "Bannerman", "BMN", "ASX", 771, "Explorer/Developer"),
 "globalatomic": ("Global Atomic Corporation", "Global Atomic", "GLO", "TSX", 796, "Explorer/Developer"),
 "urenergy": ("Ur-Energy Inc.", "Ur-Energy", "URG", "NYSE American / TSX (URE)", 990, "Producer")}
TYPE = {"fs_unit_cost_cash": "fs_c1_cost", "fs_unit_cost_aisc": "fs_aisc", "fs_npv_posttax_7.5pct": "fs_npv_posttax_7_5pct",
        "fs_npv_pretax_7.5pct": "fs_npv_pretax", "fs_npv_posttax_12pct": "fs_npv_posttax"}
RATE = {"fs_npv_pretax_7.5pct": "7.5% discount rate", "fs_npv_posttax_12pct": "12% discount rate"}
NOTE = {  # file: [(kind, note)]
 "McArthurRiver_TR_NI43101_20260930.pdf": [("basis", "2026 technical report: NPV C$5,858M is Cameco's 69.805% share, BEFORE tax, at 8%, for the remaining mine life only. The 11.9% IRR counts all past capital. Not comparable with new-mine study figures or with 100% after-tax values. The two stored prices are the START and END of one rising yearly series (US$66/lb in 2026 to US$79/lb in 2042), not two price cases.")],
 "CigarLake_TR_NI43101_20240322.pdf": [("basis", "2024 technical report: NPV C$2,459M is Cameco's 54.547% share, BEFORE tax, at 8%, for the remaining mine life from January 2024. The 8.3% IRR counts all past capital. Newer reserves and resources (31 December 2025) are in library doc 580. The two stored prices are the START and END of one yearly series (US$49/lb in 2024 to US$63/lb in 2033-2036), not two price cases.")],
 "Inkai_TR_NI43101_20241112.pdf": [("basis", "2024 technical report: NPV C$4,300M is for the whole joint venture (Kazatomprom 60%, Cameco 40%), after tax, at a 12% discount rate. Do not compare it directly with values at 8%.")],
 "RookI_CostUpdate_20240801.htm": [("superseded", "August 2024 update replaces the economics of the 2021 feasibility study (library doc 429): capital C$2,200M instead of C$1,300M. Resources and reserves were not updated."),
                                   ("price_case", "The C$6,320M value uses US$95/lb. The company's own sensitivity at US$50/lb (the 2021 study price) is C$2,100M, against C$3,465M in 2021 with the old costs. Always state the price.")],
 "WheelerRiver_CapexUpdate_20260102.pdf": [("superseded", "January 2026 update replaces the Phoenix economics of the 2023 feasibility study (library doc 428): capital C$600M instead of C$419.4M. Production, operating costs, resources and reserves are carried over from 2023."),
                                   ("basis", "Phoenix deposit only, 100% basis, Canadian dollars. The '2.6' quoted in the press is the ratio of NPV to capital, not US$2.6 billion. Denison's effective interest is 95% (90% directly plus half of JCU's 10%). The two stored prices are the LOW and HIGH end of one base-case range (US$68.89 to US$78.36/lb), not two price cases.")],
 "PLS_EngineeringReview_ASX_20250828.pdf": [("superseded", "August 2025 engineering review replaces the economics of the 2023 feasibility study (library doc 430). At the 2023 price of US$65/lb but with the new costs, the NPV is US$617M.")],
 "Roughrider_IA_SK1300_20241105.pdf": [("caution", "The US$946M after-tax NPV depends on inferred resources. The report's own case without them gives US$162M, a 19.8% IRR and a 4-year mine life. An initial assessment is the earliest study level (costs +/-50%)."),
                                   ("basis", "Initial capital is US$545.5M, or US$581.1M with pre-production costs; the NPV uses the larger amount.")],
 "Midwest_PEA_Release_20250806.htm": [("basis", "2025 PEA by Denison for Midwest Main only, 100% basis, Canadian dollars. Orano Canada holds 74.83% and Denison 25.17%; Denison's share of the NPV is C$243M. Midwest A grades are stated as % U, not % U3O8.")],
 "PinyonPlain_PFS_amended_20240306.htm": [("caution", "The report prints IRRs of 14% pre-tax and 12% after tax, but these cannot be yearly rates because the NPV at 12% is still clearly positive. They are not stored as facts; do not quote them as annual returns."),
                                   ("basis", "The US$8.7M capital is what remained to be spent: the shaft and surface plant were already built. The study covers about two years of mining and uses reserves as at 31 December 2022.")],
 "RocaHonda_TR_2022.htm": [("caution", "On the 2022 study's own assumptions (US$65/lb) the after-tax NPV at 8% is negative: -US$7.3M with inferred resources and -US$12.0M without. It is positive only at lower discount rates. 45% of the mined tonnage is inferred.")],
 "LostCreek_TRS_20251231.htm": [("caution", "The headline after-tax NPV of US$244.1M includes inferred resources; without them it is US$141.8M. The IRRs count only US$17M of past capital, so they are not comparable with new-mine returns."),
                                   ("study_status", "Producing in-situ recovery mine; technical report summary with data as at 31 December 2025, published March 2026.")],
 "Westmoreland_PEA_ASX_20260723.pdf": [("basis", "July 2026 preliminary economic assessment: NPV at 7.5% (not 8%), in US dollars, 100% basis. Initial capital of US$456M leaves out US$84M of contingency. 21% of the production target is inferred."),
                                   ("caution", "Uranium mining policy is an unresolved obstacle: the company's July 2026 release says a moratorium policy on uranium mining remains in place in Queensland. Check the current state position before treating the project as buildable.")],
 "Samphire_Scoping_ASX_20231214.pdf": [("basis", "December 2023 scoping study: NPV and capital are in Australian dollars and are midpoints of ranges (NPV A$244M-A$270M). 26% of the production target is inferred.")],
 "Honeymoon_AnnualReport_ASX_20260827.pdf": [("study_status", "Boss Energy published a new feasibility study on 27 August 2026. Library figures come from its 2026 annual report, which gives no NPV, IRR or uranium price. The earlier Enhanced Feasibility Study was withdrawn by the company in December 2025: never quote its figures."),
                                   ("basis", "Costs are in Australian dollars. 35% of the planned production is inferred. The project covers Honeymoon plus the Gould's Dam and Jasons satellite deposits.")],
 "Etango_DFS_ASX_20221206.pdf": [("basis", "December 2022 definitive feasibility study: after-tax NPV US$209M at US$65/lb, 100% basis. At US$80/lb the study gives US$435M.")],
 "Etango_FID_ASX_20261023.pdf": [("study_status", "Final investment decision taken on 23 October 2026. Forecast capital is now US$353M (+/-10%), against US$317.5M in the 2022 study. The announcement gives no new NPV or IRR, so the 2022 values rest on the older, lower capital."),
                                   ("ownership", "Since the FID, Bannerman holds 55% and CNNC Overseas 45% of the Etango Joint Venture, which owns 95% of the project. Bannerman's effective interest is therefore 52.25%.")],
 "Dasa_FS_NI43101_amended_20260113.pdf": [("caution", "The report contradicts itself on the after-tax IRR: 38.4% in some of the text, 57.0% in the tables and conclusions. Neither is stored as a fact; if asked, give both and say so."),
                                   ("basis", "Costs, price and schedule date from February 2024, although the report was re-signed in January 2026. US$67.2M already spent by the end of 2023 is left out of the US$308.3M capital. The NPV subtracts remaining capital without discounting it, which raises the value."),
                                   ("ownership", "The operating company SOMIDA is held 80% by Global Atomic and 20% by the Republic of Niger.")],
 "Letlhakane_Scoping_ASX_202503.pdf": [("study_status", "March 2025 scoping study gives capital and operating costs but NO NPV, IRR, payback or revenue. Say that the value has not been published rather than estimating it.")],
 "Kayelekera_Restart_ASX_202410.pdf": [("basis", "October 2024 restart plan, quoted from the company's quarterly report. US$50M is the capital to first uranium only; a further US$40M follows after first production. Costs are averages of the first seven years after ramp-up.")],
 "Tumas_CorporateUpdate_20250520.pdf": [("price_case", "The 2025 study results are given for three prices and no base case is named: US$577M at US$82.50/lb, US$972M at an average of US$104/lb, US$1,153M at US$110/lb. Always state the price."),
                                   ("study_status", "The final investment decision is deferred until uranium prices rise (company presentation, May 2025). The presentation does not state the discount rate."),
                                   ("ownership", "Figures are on a 100% basis; the Namibian partner Oponona has a right to a 5% interest.")],
 "Tumas_DFSReview_20231212.pdf": [("superseded", "The December 2023 economics (NPV US$570M, capital US$360.5M) are replaced by the 2025 results. Resources and reserves in the library are still the 2023 ones; a newer reserve is mentioned but was not found.")],
}
OWN = {  # file: [(company, owner, share, year)]
 "LostCreek_TRS_20251231.htm": [("NEW:urenergy", "Ur-Energy Inc.", 100, 2025)],
 "Westmoreland_PEA_ASX_20260723.pdf": [("NEW:laramide", "Laramide Resources Ltd.", 100, 2026)],
 "Samphire_Scoping_ASX_20231214.pdf": [("NEW:alligator", "Alligator Energy Ltd", 100, 2023)],
 "Etango_FID_ASX_20261023.pdf": [("NEW:bannerman", "Bannerman Energy Ltd", 52.25, 2026), (None, "CNNC Overseas Limited", 42.75, 2026), (None, "One Economy Foundation", 5, 2022)],
 "Dasa_FS_NI43101_amended_20260113.pdf": [("NEW:globalatomic", "Global Atomic Corporation", 80, 2026), (None, "Republic of Niger", 20, 2026)],
 "Kayelekera_Restart_ASX_202410.pdf": [(17, "Lotus Resources Limited", 85, 2024)],
 "Tumas_CorporateUpdate_20250520.pdf": [(20, "Deep Yellow Limited", 100, 2025)]}
OWNFIX = [(3547, 550, 100), (3548, 554, 74.83), (3549, 553, 25.17), (3553, 553, 95), (3556, 559, 100)]   # existing rows without company/share


def clean(s):
    return re.sub(r"(?i)\s*(sensitivity, )?not (the )?(base|headline) case:?\s*|sensitivity:\s*", " ", s).strip()


out = []
for f, (occ, prj, comp, pname, pstat) in ASSIGN.items():
    o = objs[f]; rows = []; facts = {}; order = []; dropped = []
    for r in o["resources"]:
        kst = r.get("kst") is not None
        eff = r.get("effective_date"); en = ""
        if eff and len(eff) == 7: eff += "-01"; en = " [effective date given as month only]"
        note = "; ".join(x for x in (r["deposit"], f"cut-off {r['cutoff']}" if r.get("cutoff") else None, f"basis {r['basis']}" if r.get("basis") else "share basis not stated",
                                     f"resources {r['inclusive']}" if r.get("inclusive") and r["inclusive"] != "not stated" and r["class"] not in ("Proven", "Probable") else None) if x)
        gu = (r["grade_unit"] or "").strip()
        rows.append({"commodity_id": 1102, "class": r["class"], "standard": r.get("standard") or "", "eff": eff, "t": r["kst"] if kst else r["kt"], "tu": "k short tons" if kst else "kt",
                     "grade": r["grade"], "gu": gu, "cont": r.get("contained_mlb"), "cu": "Mlb U3O8" if r.get("contained_mlb") is not None else None, "zone": r["deposit"],
                     "note": note + en + f" (p{r['page']})", "occ": next((i for rx, i in DEPOCC if rx.search(r["deposit"])), None)})
    extra = []
    for x in o["facts"]:
        t, v, u, txt = x["type"], x["value"], x["unit"], x["text"]
        if (t == "fs_payback" and "calendar" in u) or (f.startswith("Pinyon") and "irr" in t) or (f.startswith("Dasa") and t == "fs_irr_posttax") or f.startswith("Etango_FID"):
            dropped.append((t, v, u)); continue
        if t in ("fs_payback", "fs_mine_life") and "month" in u: v, txt, u = round(v / 12, 2), txt + f" (stated as {v:g} months)", "years"
        if u in ("US$/lb", "C$/lb", "A$/lb"): u += " U3O8"
        if t in RATE: txt = f"{RATE[t]}; {txt}"
        nt = TYPE.get(t, t)
        if nt in ("fs_total_production", "fs_recovery"): extra.append(f"{'Recovery' if nt == 'fs_recovery' else 'Total production'} {v:g} {u}: {clean(txt)[:170]}"); continue
        key = nt
        if nt == "fs_price_assumption" and nt in facts and not re.search("(?i)reserves|sensitiv", txt) and not f.startswith("Inkai"): key = nt + "#2"
        if key not in facts:
            facts[key] = {"type": nt, "value": v, "unit": u, "text": f"{txt} (p{x['page']})", "also": []}; order.append(key)
        else:
            facts[key]["also"].append(f"{v:g} {u}: {re.sub('(?i)base[- ]case', 'main case', clean(txt))[:150]} (p{x['page']})")
    for k in order:
        a = facts[k].pop("also")
        if a: facts[k]["text"] += " | Also stated: " + " | ".join(a)
    k = next((k for k in ("fs_mine_life", "fs_annual_production", "fs_c1_cost", "fs_initial_capex") if k in facts), None)
    if extra: facts[k]["text"] += " | " + " | ".join(extra)
    title = re.sub(r"\s*\((press release|presentation|news release|ASX announcement[^)]*)\)$", "", o["title"])
    short = re.split(r"\s*(?:\(|,| / | quoting )", o["document_type"])[0]
    out.append({"file": f, "title": f"{title} ({o['pdate'][:4]}) - Interzona summary (own words)" if o["pdate"][:4] not in title else f"{title} - Interzona summary (own words)",
                "dtype": (short + " (summary)")[:50], "srctype": o["document_type"], "pdate": o["pdate"], "text": o["summary"], "occ": occ, "prj": prj, "comp": comp, "pname": pname, "pstat": pstat,
                "rows": rows, "facts": [facts[k] for k in order], "notes": NOTE.get(f, []), "own": OWN.get(f, []), "dropped": dropped})
for o in out:
    for r in o["rows"]:
        for k, n in (("gu", 20), ("cu", 20), ("class", 30), ("standard", 30), ("tu", 20)): assert len(r[k] or "") <= n, (o["file"], k, r[k])
    assert all(len(x["unit"]) <= 30 for x in o["facts"]), o["file"]
    assert len({(x["type"]) for x in o["facts"] if x["type"] != "fs_price_assumption"}) == sum(x["type"] != "fs_price_assumption" for x in o["facts"])
assert set(objs) == set(ASSIGN)
json.dump({"companies": COMPANIES, "ownfix": OWNFIX, "docs": out}, open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print("docs", len(out), "rows", sum(len(o["rows"]) for o in out), "facts", sum(len(o["facts"]) for o in out), "notes", sum(len(o["notes"]) for o in out))
