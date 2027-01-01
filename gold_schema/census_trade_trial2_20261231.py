"""TRIAL, part 2 (nothing is loaded): the same monthly US import figures as census_trade_trial_20261231.py for the other critical minerals.
Usage: python census_trade_trial2_20261231.py --fetch   -> download (cached, 3 at a time; rerun to fill gaps)
       python census_trade_trial2_20261231.py --lines   -> list every 10-digit product line found, with units and size
       python census_trade_trial2_20261231.py --grade   -> compare with USGS annual prices and grade each mineral

Grades (rules fixed before the results were seen):
  A price guide  = figures in at least 30 of 34 months, typical month-to-month change 10 % or less, under 25 % of months flagged as thin, and
                   within 35 % of the USGS price in 2024 and 2025 with the 2024-25 change within 20 points
  B trend only   = the same coverage, typical change 15 % or less, and either no USGS price on the same basis or the same direction of change
  C volumes only = anything else
A month is thin when its quantity is under 25 % of the median month, or only one country supplied it.
"""
import csv, json, os, statistics, sys
from collections import defaultdict
import census_trade_trial_20261231 as t

# product-code prefixes (4 or 6 digits); the 10-digit lines and their wording come from the Census itself
PREFIXES = """8112 282560 261100 284180 8101 720280 810520 282200 2846 280530 850511 8104 260200 8111 720211 720219 720230 261210 284410 284420
282520 282580 720292 720293 8103 261590 810820 261400 811221 720241 261000 280461 280469 8106 280450 280480 8109 261510 252921 252922 251110 252800
310420 251010 711021 711031 711041 251990 380110 280429 280519""".split()
LB, OZ = 2.20462, 32.1507  # $/lb and $/troy oz to $/kg
# mineral, file prefix, 10-digit lines, USGS series_id, factor to $/kg, same basis? (False = compare the direction only)
T = [
 ("Lithium carbonate", "283691", ["2836910010", "2836910050"], 136, 0.001, True), ("Antimony metal", "811010", ["8110100000"], 72, LB, True),
 ("Graphite, natural crystalline flake", "250410", ["2504101000"], 119, 0.001, True), ("Vanadium pentoxide", "282530", ["2825300010"], 225, LB, True),
 ("Gallium metal", "8112", ["8112921000"], 114, 1, True), ("Germanium metal", "8112", ["8112926000"], 116, 1, True),
 ("Germanium dioxide", "282560", ["2825600010"], 117, 1, True), ("Indium metal", "8112", ["8112923000"], 124, 1, True),
 ("Hafnium metal", "8112", ["8112310000"], 234, 1, True), ("Rhenium metal", "8112", ["8112415000"], 179, 1, True),
 ("Niobium metal", "8112", ["8112924000"], None, 1, False), ("Ferroniobium", "720293", ["7202938000"], 148, 1, False),
 ("Tungsten concentrate (weight basis unconfirmed)", "261100", ["2611006000"], 224, 0.1 / 0.793, False), ("Ammonium tungstate (W content)", "284180", ["2841800010"], 224, 0.1 / 0.793, False),
 ("Tungsten powder", "8101", ["8101100000"], 224, 0.1 / 0.793, False), ("Cobalt metal", "810520", ["8105206000"], 102, LB, True),
 ("Cobalt oxides and hydroxides", "282200", ["2822000000", "2822000010", "2822000090"], 102, LB, False),
 ("Neodymium magnets (per piece)", "850511", ["8505110070"], None, 1, False), ("Cerium oxides", "2846", ["2846100010"], 165, 1, True),
 ("Lanthanum oxides", "2846", ["2846902005"], 164, 1, True), ("Yttrium or scandium oxides", "2846", ["2846902015"], 226, 1, False),
 ("Rare earth compounds, other", "2846", ["2846908090"], None, 1, False), ("Magnesium, 99.8 %", "8104", ["8104110000"], 137, LB, True),
 ("Magnesium alloys", "8104", ["8104190000"], 137, LB, False), ("Manganese ore, 47 % or more", "260200", ["2602000060"], 139, 1, False),
 ("Manganese flake", "8111", ["8111004700"], None, 1, False), ("Ferromanganese, high carbon", "720211", ["7202115000"], None, 1, False),
 ("Silicomanganese", "720230", ["7202300000", "7202300060", "7202300090"], None, 1, False), ("Uranium ores and concentrates", "261210", ["2612100000"], None, 1, False),
 ("Natural uranium oxide", "284410", ["2844102010"], None, 1, False), ("Natural uranium hexafluoride", "284410", ["2844102025"], None, 1, False),
 ("Enriched uranium fluoride", "284420", ["2844200020"], None, 1, False), ("Lithium hydroxide and oxide", "282520", ["2825200000"], None, 1, False),
 ("Antimony oxides", "282580", ["2825800000"], 72, LB, False), ("Ferrovanadium", "720292", ["7202920000"], 225, LB, False),
 ("Tantalum powder", "8103", ["8103200030"], None, 1, False), ("Tantalum ores", "261590", ["2615906060"], 210, 1, False),
 ("Titanium sponge", "810820", ["8108200010"], 218, 1, True), ("Ilmenite", "261400", ["2614006020"], 222, 0.001, True),
 ("Chromium metal", "811221", ["8112210000"], 95, LB, True), ("Ferrochromium, high carbon", "720241", ["7202410000"], 94, LB, False),
 ("Chromite ore, 46 % or more", "261000", ["2610000060"], 93, 0.001, True), ("Silicon, 99.99 % and purer", "280461", ["2804610000"], None, 1, False),
 ("Silicon metal, 99-99.99 %", "280469", ["2804691000"], 202, LB / 100, True), ("Bismuth, over 99.99 %", "8106", ["8106100000"], 79, LB, True),
 ("Bismuth, other", "8106", ["8106900000"], 79, LB, True), ("Tellurium", "280450", ["2804500020"], 211, 1, True), ("Arsenic metal", "280480", ["2804800000"], 73, LB, True),
 ("Zirconium ores", "261510", ["2615100000"], 232, 0.001, True), ("Fluorspar, acid grade", "252922", ["2529220000"], 112, 0.001, True),
 ("Fluorspar, 97 % or less", "252921", ["2529210000"], 113, 0.001, True), ("Barite, ground", "251110", ["2511101000"], 75, 0.001, True),
 ("Sodium borates", "252800", ["2528000005"], 80, 0.001, False), ("Helium (thousand m3)", "280429", ["2804290010"], None, 1, False),
 ("Palladium", "711021", ["7110210000"], 153, OZ, True), ("Rhodium", "711031", ["7110310000"], 156, OZ, True), ("Iridium", "711041", ["7110410010"], 155, OZ, True),
 ("Ruthenium", "711041", ["7110410030"], 157, OZ, True), ("Magnesia, dead-burned and fused", "251990", ["2519901000"], None, 1, False),
 ("Synthetic spherical graphite", "380110", ["3801105010"], None, 1, False), ("Lithium metal", "280519", ["2805199010"], None, 1, False),
]
U = {"KG": 1, "T": 1000, "GM": 0.001, "CGM": 0.001, "NO": 1, "KM3": 1}  # CGM = grams of contained metal; NO = pieces; KM3 = thousand m3


def grade():
    from load_gbase_grids_20261222 import connect
    g, c = connect()
    try:
        c.execute("select series_id, extract(year from period_start)::int, value from markets.prices where series_id = any(%s) and value is not null", ([x[3] for x in T if x[3]],))
        ref = {(a, b): float(v) for a, b, v in c.fetchall()}
    finally: g.rollback(); g.close()
    months = [f"{y}-{m:02d}" for y in (2024, 2025, 2026) for m in range(1, 13) if (y, m) <= (2026, 10)]
    res, out = [], []
    for name, pre, codes, sid, f, same in T:
        det, _ = t.parse([json.load(open(t.path(pre, a), encoding="utf-8")) for a, _ in t.PERIODS])
        m = {}; lost = tot = 0.0
        for d in det:
            if d["I_COMMODITY"] not in codes: continue
            tot += d["val"]; u = d["UNIT_QY1"]
            if u not in U: sys.exit(f"{name}: unknown unit {u}")
            if not d["qty"]: lost += d["val"]; continue
            x = m.setdefault(d["time"], [0.0, 0.0, {}]); x[0] += d["val"]; x[1] += d["qty"] * U[u]; x[2][d["CTY_NAME"]] = x[2].get(d["CTY_NAME"], 0) + d["val"]
        med = statistics.median(v[1] for v in m.values())
        thin = {k for k, v in m.items() if v[1] < 0.25 * med or len(v[2]) == 1}
        pr = {k: v[0] / v[1] for k, v in m.items()}; ks = sorted(pr)
        ch = statistics.median(abs(pr[b] / pr[a] - 1) for a, b in zip(ks, ks[1:]))
        yr = {y: sum(v[0] for k, v in m.items() if k[:4] == y) / q for y in ("2024", "2025", "2026") if (q := sum(v[1] for k, v in m.items() if k[:4] == y))}
        r = {y: ref[(sid, int(y))] * f for y in ("2024", "2025") if (sid, int(y)) in ref}
        both = len(r) == 2 and {"2024", "2025"} <= set(yr)
        mine, theirs = (yr["2025"] / yr["2024"] - 1, r["2025"] / r["2024"] - 1) if both else (None, None)
        lev = [yr[y] / r[y] - 1 for y in ("2024", "2025")] if both and same else None
        cov = len(m) >= 30 and len(thin) < 0.25 * len(m)
        if cov and ch <= .10 and lev and max(map(abs, lev)) <= .35 and abs(mine - theirs) <= .20: G = "A"
        elif cov and ch <= .15 and (not both or mine * theirs > 0 or abs(mine - theirs) <= .10): G = "B"
        else: G = "C"
        by = {}
        for v in m.values():
            for k, a in v[2].items(): by[k] = by.get(k, 0) + a
        top = max(by, key=by.get); sh = by[top] / sum(by.values())
        pc = lambda x: "-" if x is None else f"{100 * x:+.0f}%"
        res.append((G, name, len(m), len(thin), f"{100 * ch:.0f}%", *(f"{yr[y]:,.4g}" if y in yr else "-" for y in ("2024", "2025", "2026")), f"{pr[ks[-1]]:,.4g} ({ks[-1]})",
                    "/".join(map(pc, lev)) if lev else "-", f"{pc(mine)} / {pc(theirs)}", f"{top} {100 * sh:.0f}%", f"{100 * lost / tot:.1f}%"))
        for k in ks: out.append({"grade": G, "mineral": name, "codes": " ".join(codes), "month": k, "value_usd": m[k][0], "quantity": m[k][1], "usd_per_unit": pr[k], "countries": len(m[k][2]), "thin": k in thin})
    print("grade | mineral | months | thin | typical change | 2024 | 2025 | 2026 ($/kg unless named) | latest | level vs USGS 24/25 | change 24-25 ours / USGS | top country | value without quantity")
    for r in sorted(res, key=lambda r: r[0]): print(*r, sep=" | ")
    p = os.path.join(t.CACHE, "part2_monthly.csv")
    with open(p, "w", newline="", encoding="utf-8") as fh: w = csv.DictWriter(fh, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
    print("Monthly figures:", p)
    return {r[1]: r[0] for r in res}


if __name__ == "__main__":
    if sys.argv[1:] == ["--fetch"]:
        t.MINERALS = [(p, p) for p in PREFIXES]; t.fetch(); print("all files present")
    elif sys.argv[1:] == ["--lines"]:
        for p in PREFIXES:
            det, tot = t.parse([json.load(open(t.path(p, a), encoding="utf-8")) for a, _ in t.PERIODS])
            x = defaultdict(lambda: [0.0, set(), set(), 0.0])
            for d in det: r = x[(d["I_COMMODITY"], d["I_COMMODITY_SDESC"])]; r[0] += d["val"]; r[1].add(d["UNIT_QY1"]); r[2].add(d["time"]); r[3] += d["qty"]
            bad = t.check_totals(det, tot)
            print(f"{p}: totals agree {len(tot) - len(bad)}/{len(tot)}")
            for (c, n), r in sorted(x.items()): print(f"  {c} | {n} | ${r[0] / 1e6:,.1f}M | {'/'.join(map(str, r[1]))} | {len(r[2])} months | qty {r[3]:,.0f}")
    elif sys.argv[1:] == ["--grade"]: grade()
    else: sys.exit(__doc__)
