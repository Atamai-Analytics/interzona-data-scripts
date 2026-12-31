"""Two plausibility limits per analyte, and the one check every geochemistry loader should run before it saves results.
  IMPOSSIBLE  above the richest natural mineral (native metal, 100 %, for gold and the platinum group: panned concentrates can be mostly gold): keep the value, status SUSPECT, not used in statistics
  UNUSUAL     above normal ore grade: keep and use, but list for review (often real ore, sometimes ppb labelled ppm or ppm labelled %)
Based on geochem.analytes.plausible_max_value/_notes; oxides are derived from their element so that the two always agree. All limits here in %.
Use in a loader:  from result_limits import check;  level = check("Cu", "ppm", 950000)   -> 'IMPOSSIBLE' | 'UNUSUAL' | None
                  over = {"U": 60} in check(..., over=over) raises the UNUSUAL limit for a survey of known ore.
The database copy (geochem.analytes.impossible_above_pct / unusual_above_pct) is written by add_analyte_limits_20261231.py.
Every geochemistry loader calls screen(c, SOURCE) before it commits (canada_load_common does it for you); qc_results.py calls it too.
Test: python result_limits.py"""
TOL = 1.03   # assay tolerance on the mineral maximum
# element: (mineral maximum %, unusual above %, why)
E = dict(
 Ag=(87, 1, "argentite 87.1 %; bonanza ore about 1 %"), Al=(53, 35, "corundum 52.9; gibbsite 34.6"), As=(73, 20, "loellingite 72.8, realgar 70"), Au=(100, .02, "native gold in panned concentrates; high-grade ore under 100 g/t, limit 200 g/t"),
 B=(19, 5, "boracite 19, colemanite 15"), Ba=(70, 59, "witherite 69.6; barite 58.8"), Be=(16, .5, "phenakite 15.7, beryl 5"), Bi=(82, 5, "bismuthinite 81.3"), Br=(1, .1, "brines and evaporites"),
 C=(100, 90, "graphite, diamond"), Ca=(72, 41, "lime 71.5; calcite 40"), Cd=(78, 1, "greenockite 77.8"), Ce=(39, 10, "monazite"), Cl=(61, 50, "halite 60.7"), Co=(65, 5, "heterogenite 64, cobaltite 35.5"),
 Cr=(50, 40, "chromite 46.5"), Cs=(43, 1, "pollucite 42.6"), Cu=(80, 35, "chalcocite 79.8; chalcopyrite 34.6"), Dy=(7, 1, "xenotime"), Er=(5.3, .8, "xenotime"), Eu=(.22, .05, "monazite 0.1"), F=(54.5, 49, "cryolite 54.3; fluorite 48.7"),
 Fe=(90, 72.5, "native iron; magnetite 72.4"), Ga=(1, .1, "no primary mineral"), Gd=(3.1, .5, "xenotime 3"), Ge=(7, .5, "argyrodite 6"), Hf=(5, .5, "zircon up to 3"), Hg=(86.5, 10, "cinnabar 86.2"), Ho=(1.8, .15, "xenotime 1.7"),
 I=(1, .1, "evaporites 0.05"), In=(5, .1, "roquesite 27.7 only as grains"), Ir=(100, .0005, "osmiridium concentrates"), K=(55, 15, "sylvite 52.4; orthoclase 14"), La=(21.5, 5, "monazite 21"), Li=(4, 2, "spodumene 3.73"), Lu=(.9, .05, "xenotime 0.87"),
 Mg=(62, 42, "periclase 60.3; brucite 41.7"), Mn=(65, 60, "pyrolusite 63.2"), Mo=(60, 5, "molybdenite 59.9"), Na=(45, 40, "natrite 43.4; halite 39.3"), Nb=(55, 5, "columbite 55"), Nd=(15.5, 5, "monazite 15"), Ni=(65, 15, "millerite 64.7"),
 Os=(100, .0002, "osmiridium concentrates"), P=(20, 18.6, "apatite 18.5"), Pb=(87, 70, "galena 86.6"), Pd=(100, .005, "reef ore under 10 g/t, limit 50 g/t"), Pr=(4.2, 2, "monazite 4"), Pt=(100, .005, "reef ore under 10 g/t, limit 50 g/t"), Rb=(5, 2, "lepidolite 1.5"),
 Re=(.5, .01, "molybdenite up to 0.3"), Rh=(100, .0005, "PGE concentrates"), Ru=(100, .0005, "PGE concentrates"), S=(100, 54, "native sulfur 100; pyrite 53.4"), Sb=(72, 30, "stibnite 71.7"), Sc=(1, .1, "ore about 0.04"), Se=(10, .5, "ore about 0.1"), Si=(47, 47, "quartz 46.7"),
 Sm=(2.6, 1, "monazite 2.5"), Sn=(79, 20, "cassiterite 78.8"), Sr=(60, 48, "strontianite 59.4; celestite 47.7"), Ta=(70, 1, "microlite 70"), Tb=(.87, .1, "xenotime 0.86"), Te=(60, .5, "calaverite 57"), Th=(88, 1, "thorianite 87.9"), Ti=(62, 60, "rutile 60"),
 Tl=(5, .1, "ore under 0.1"), Tm=(.9, .05, "xenotime 0.9"), U=(88.2, 1, "uraninite 88.1"), V=(43, 5, "patronite 42"), W=(65, 5, "scheelite 63.9"), Y=(48.5, 5, "xenotime 48.3"), Yb=(5.4, 1, "xenotime 5.4"), Zn=(67.2, 60, "sphalerite 67.1"), Zr=(74.1, 5, "baddeleyite 74; zircon 49.5"))
# oxide: (element, weight fraction of the element)
O = dict(Al2O3=("Al",.529),BaO=("Ba",.896),Bi2O3=("Bi",.897),CaO=("Ca",.715),CeO2=("Ce",.814),Cr2O3=("Cr",.684),Cu2O=("Cu",.888),Dy2O3=("Dy",.871),Er2O3=("Er",.875),Eu2O3=("Eu",.864),Fe2O3=("Fe",.699),FETO3=("Fe",.699),FeO=("Fe",.777),Ga2O3=("Ga",.744),
 Gd2O3=("Gd",.868),HfO2=("Hf",.848),Ho2O3=("Ho",.873),K2O=("K",.83),La2O3=("La",.853),Li2O=("Li",.464),Lu2O3=("Lu",.879),MgO=("Mg",.603),Mn2O3=("Mn",.696),Mn3O4=("Mn",.72),MnO=("Mn",.774),MnO2=("Mn",.632),Na2O=("Na",.742),Nd2O3=("Nd",.857),NiO=("Ni",.786),
 P2O5=("P",.436),PbO=("Pb",.928),Rb2O=("Rb",.914),SiO2=("Si",.467),Sm2O3=("Sm",.862),SnO2=("Sn",.788),SrO=("Sr",.846),Tb4O7=("Tb",.85),ThO2=("Th",.879),TiO2=("Ti",.6),U3O8=("U",.848),V2O3=("V",.68),V2O5=("V",.56),WO3=("W",.793),Yb2O3=("Yb",.878),ZnO=("Zn",.803),ZrO2=("Zr",.74))
L = {a: (min(100, h * TOL), u) for a, (h, u, _) in E.items()}
L.update({o: (min(100, E[e][0] * TOL / f), min(100, E[e][1] / f)) for o, (e, f) in O.items()})
L.update({a: (100, 100) for a in ("CaCO3", "FeCO3", "MgCO3", "MnCO3", "MoS2", "H2O", "S2O", "SO3", "SO4", "LOI", "Moisture", "Nitrogen", "Hydrogen", "Helium", "LOF")}); L.update(CO2=(52.5, 48.5), ZnO=(100, 74.7), YFe3=(72, 14.4), Sum=(110, 105), OsIr=(100, .01))
PCT = {"%": 1, "ppm": 1e-4, "ppb": 1e-7}
def check(analyte, unit, value, over=None):
    if value is None or unit not in PCT or analyte not in L: return None
    v = float(value) * PCT[unit]; h, u = L[analyte]; u = max(u, (over or {}).get(analyte, 0))
    return "IMPOSSIBLE" if v > h * (1 + 1e-9) else "UNUSUAL" if v > u * (1 + 1e-9) else None
def screen(c, source, over=None):
    """Run inside the loader's transaction after the results and their classifications are inserted, before the commit. Uses the limits saved in geochem.analytes.
    1. a result with a '<' or '>' sign that is still used in statistics -> BELOW_DL_QUALIFIED / ABOVE_UDL
    2. IMPOSSIBLE -> SUSPECT, not used in statistics (the value is kept)
    3. UNUSUAL -> nothing changed; printed by group (analyte, unit, package) for review. One repeated value, or a whole group far from the rest, means a label error.
    over = {"U": 60}: raises the UNUSUAL limit, in %, for a survey of known ore. Returns {"signed": ids, "impossible": ids, "unusual": rows}."""
    c.execute("SELECT c.relname FROM pg_inherits i JOIN pg_class c ON c.oid = i.inhrelid WHERE i.inhparent = 'geochem.analytical_results'::regclass AND pg_get_expr(c.relpartbound, c.oid) = %s", (f"FOR VALUES IN ('{source}')",))
    row = c.fetchone(); assert row, f"no results partition for {source}"
    R = "geochem." + row[0]; K = R.replace("analytical_results", "result_classifications")
    c.execute(f"""UPDATE {K} k SET result_status = CASE r.qualifier_code WHEN '>' THEN 'ABOVE_UDL' ELSE 'BELOW_DL_QUALIFIED' END, use_in_statistics = false,
                    dl_value = CASE WHEN r.qualifier_code = '<' THEN coalesce(k.dl_value, r.lower_detection_limit, r.value) ELSE k.dl_value END
                  FROM {R} r WHERE r.result_id = k.result_id AND k.source_system = %s AND k.use_in_statistics AND r.qualifier_code IN ('<', '>') RETURNING k.result_id""", (source,))
    signed = [x[0] for x in c.fetchall()]
    c.execute("SELECT analyte_id, analyte_code, impossible_above_pct::float8, unusual_above_pct::float8 FROM geochem.analytes WHERE impossible_above_pct IS NOT NULL"); A = {i: (a, h, max(u, (over or {}).get(a, 0))) for i, a, h, u in c.fetchall()}
    V = ",".join(f"({i},{h!r}::float8,{u!r}::float8)" for i, (a, h, u) in A.items()); PC = "(r.value * CASE r.unit_code WHEN '%%' THEN 1 WHEN 'ppm' THEN 1e-4 WHEN 'ppb' THEN 1e-7 END)::float8"
    c.execute(f"""WITH l(analyte_id, h, u) AS (VALUES {V}), x AS MATERIALIZED (SELECT r.result_id, r.analyte_id, r.unit_code, r.package_id, r.value, {PC} > l.h * (1 + 1e-9) AS impossible FROM {R} r JOIN l USING (analyte_id)
                  WHERE r.is_active AND {PC} > least(l.u, l.h) * (1 + 1e-9)) SELECT x.* FROM x JOIN {K} k USING (result_id) WHERE k.use_in_statistics AND k.source_system = %s""", (source,))
    X = c.fetchall(); bad = [x[0] for x in X if x[5]]; odd = [(x[0], A[x[1]][0], x[2], x[3], float(x[4])) for x in X if not x[5]]
    c.execute(f"UPDATE {K} SET result_status = 'SUSPECT', use_in_statistics = false WHERE source_system = %s AND result_id = ANY(%s)", (source, bad))
    print(f"limits check {source}: {len(signed):,} signed results taken out of statistics, {len(bad):,} impossible -> SUSPECT, {len(odd):,} unusual to review")
    G = {}
    for _, a, u, p, v in odd: G.setdefault((a, u, p), []).append(v)
    for (a, u, p), v in sorted(G.items(), key=lambda q: -len(q[1]))[:25]:
        v.sort(); top = max(set(v), key=v.count); print(f"   {a} package {p}: {len(v):,} results, middle {v[len(v) // 2]:g} {u}, highest {v[-1]:g} {u}" + (f"  <- {v.count(top)} are exactly {top:g}" if v.count(top) > max(5, .5 * len(v)) else ""))
    return {"signed": signed, "impossible": bad, "unusual": odd}
if __name__ == "__main__":
    for a, u, v, want in [("Cu", "ppm", 950000, "IMPOSSIBLE"), ("Cu", "%", 34, None), ("Cu", "%", 40, "UNUSUAL"), ("Au", "ppb", 200000, None), ("Au", "ppm", 434700, "UNUSUAL"), ("Pd", "ppm", 4366, "UNUSUAL"), ("Rh", "%", 101, "IMPOSSIBLE"),
                          ("U3O8", "%", 66.9, "UNUSUAL"), ("SiO2", "%", 100, None), ("SiO2", "%", 101, "IMPOSSIBLE"), ("S", "%", 100, "UNUSUAL"), ("Fe2O3", "%", 100, None), ("Zn", "mg/L", 9e9, None), ("Xx", "%", 500, None), ("Hg", "ppb", 36111, None)]:
        assert check(a, u, v) == want, (a, u, v, check(a, u, v), want)
    assert check("U", "%", 40, {"U": 60}) is None and check("U", "%", 95, {"U": 100}) == "IMPOSSIBLE"
    for a, (h, u) in L.items(): assert 0 < u <= h, a
    print("ok,", len(L), "analytes")
