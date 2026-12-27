"""Nova Scotia (Open Government Licence - Nova Scotia v1.1): mineral occurrences, drill holes, core geochemistry and rock analyses.

  --dry   read, apply every rule, print counts (read-only session)     --load   one transaction     --undo   remove everything added

DP ME 2 v13   -> core.occurrences (one per Occ_num; the source repeats a number at several points) + rock analyses, source CANADA_NS_MODB
DP ME 3 v6    -> drilling.drillholes, source CANADA_NS_DRILL (positions approximate, no assays)
DP ME 550 v1  -> core samples of those holes. Values are taken from the laboratory certificates in the package: they equal every number in the
                 published layers and give the detection limits, which the layers replace by -999999
"""
import collections, csv, difflib, glob, os, re, sys, warnings
import pyogrio
from pyproj import Transformer
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from load_gbase_grids_20261222 import connect
import canada_load_common_20261227 as K
warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
D = "D:/CriticalMineralsDB/Canada/NovaScotia_20261227/extracted/"
TAG, XID = "novascotia_20261227", "NS_DNR"
BACKUP = os.path.join(HERE, "novascotia_attach_backup_20261227.csv")
MODE = [a for a in ("--dry", "--load", "--undo") if a in sys.argv]; assert len(MODE) == 1, __doc__
MODE = MODE[0]
con, c = connect(); con.rollback(); con.autocommit = False
if MODE == "--dry": con.set_session(readonly=True)
c.execute("SET statement_timeout = 0")
if MODE == "--undo":
    K.undo(c, TAG, [("CANADA_NS_DRILL", "canada_ns_drill"), ("CANADA_NS_MODB", "canada_ns_modb")])
    if os.path.exists(BACKUP):
        for r in csv.DictReader(open(BACKUP, encoding="utf-8")):
            c.execute("UPDATE core.occurrences SET comments = %s, modified_by = %s, modified_date = now() WHERE occurrence_id = %s AND modified_by = %s", (r["comments"] or None, TAG + "_undo", int(r["occurrence_id"]), TAG))
    c.execute("DELETE FROM core.occurrence_commodities WHERE created_by = %s", (TAG,)); c.execute("DELETE FROM core.occurrences WHERE created_by = %s", (TAG,)); print("occurrences", c.rowcount)
    con.commit(); print("UNDONE"); sys.exit()


def lay(pat, layer):
    return pyogrio.read_dataframe(glob.glob(D + pat, recursive=True)[0], layer=layer, read_geometry=False)


def t(v):
    s = "" if v is None or v != v else re.sub(r"\s+", " ", str(v)).strip()
    return None if s.lower() in ("", "no data", "nodat", "nd", "none", "unknown", "no core", "not available") else s


back = Transformer.from_crs(2961, 4617, always_xy=True)   # UTM 20N NAD83(CSRS) -> geographic; within about 1-2 m of WGS84
LIM = K.limits(c); LIM["S"] = 100
inside = lambda la, lo: 43.2 < la < 47.4 and -66.6 < lo < -59.5

# ------------------------------------------------------------------ 1. occurrences
MAP = {k.lower(): v for k, v in {"Gypsum": "Gypsum", "Diatomite": "Diatomite", "Barite": "Baryte", "Zeolite": "Zeolite", "Salt": "Salt", "Garnet": "Garnet", "Silica": "Silica Sand", "Si": "Si", "graphite": "Graphite",
       "Quartz": "Quartz", "Potash Salts": "Potash", "Potash": "Potash", "Pyrite": "Pyrite", "Celestite": "Sr", "Feldspar": "Feldspar", "K-feldspar": "Feldspar", "Albite": "Feldspar", "Kaolinite": "Kaolin", "Siderite": "Fe",
       "Aluminium": "Al", "Sulphur": "S", "wollastonite": "Wollastonite", "Muscovite": "Mica", "Mica": "Mica", "Anhydrite": "Anhydrite", "Pyrophyllite": "Pyrophyllite", "C": "Graphite"}.items()}
for e in "Cu Au Fe Pb Zn Ag As Mn Ba Mo W U F Sn Bi Be Co Sb Ni Ti Zr Li Hg Cd Sr Ta Pt REE Nb Mg Te In Cr Rb Pd V Ge Ga Y Th".split(): MAP[e.lower()] = e
c.execute("SELECT lower(commodity_name), commodity_id FROM core.commodities"); GN = dict(c.fetchall()); assert all(v.lower() in GN for v in MAP.values()), [v for v in MAP.values() if v.lower() not in GN]
MO = "dp002*/**/*.gdb"
mo, com, strat = lay(MO, "d002nsmo_mineral_occurrences"), lay(MO, "COMM"), lay(MO, "STRAT")
cl = collections.defaultdict(list); hs = collections.defaultdict(list)
for r in com.sort_values("ORD").itertuples(): cl[r.OCC_NUMBER.strip()].append(r.COMMODITY.strip())
for r in strat.itertuples(): hs[r.OCC_NUMBER.strip()].append(", ".join(x for x in (t(r.HOST_ROCK), t(r.STRAT_UNIT), t(r.AGE)) if x))
ST = {"Past Producer": "PAST_PRODUCER", "Producer": "PRODUCER", "Prospect": "PROSPECT", "Deposit": "PROSPECT"}
occ, st = [], collections.Counter()
for no, g in mo.groupby(mo.Occ_num.str.strip()):
    g = g.assign(d=(g.E_u83z20_m - g.E_u83z20_m.median()) ** 2 + (g.N_u83z20_m - g.N_u83z20_m.median()) ** 2).sort_values("d"); r = g.iloc[0]
    raw = list(dict.fromkeys(cl.get(no, []) + [x.strip() for v in g.Comm_list if v for x in v.split(",") if x.strip()]))
    names = list(dict.fromkeys(MAP[x.lower()] for x in raw if x.lower() in MAP)); s0 = t(r.Status)
    if s0 in ("Till Anomaly", "Drift"): st["left out: till or drift anomaly, not a mineral site"] += 1; continue
    if not names: st["left out: construction stone, clay, shale, limestone or coal only"] += 1; continue
    spread = max(((g.E_u83z20_m.max() - g.E_u83z20_m.min()) ** 2 + (g.N_u83z20_m.max() - g.N_u83z20_m.min()) ** 2) ** .5, 0)
    lat, lon = float(r.Lat_WM84dd), float(r.Lon_WM84dd); assert inside(lat, lon), (no, lat, lon)
    facts = "; ".join(x for x in [f"Nova Scotia mineral occurrence {no}: {s0}; commodities {', '.join(raw)}", f"minerals {t(r.Min_list)}" if t(r.Min_list) else "", f"{t(r.County)} County" if t(r.County) else "",
        f"host {' / '.join(list(dict.fromkeys(hs[no]))[:3])}" if hs.get(no) else "", f"{len(g)} points in the source, up to {spread:,.0f} m apart (the middle one is used)" if len(g) > 1 else "",
        "loose rock, not in place" if s0 in ("Float", "Boulder") else "", "placer" if s0 == "Placer" else "", "Source: Nova Scotia Department of Natural Resources, DP ME 2 v13, extracted May 2025"] if x)
    occ.append(dict(no=no, name=t(r.Name) or no, lat=lat, lon=lon, cids=[GN[n.lower()] for n in names], status=ST.get(s0, "OCCURRENCE"), dep=s0 in ("Deposit", "Past Producer", "Producer"), facts=facts, names=names))
    st["status " + ST.get(s0, "OCCURRENCE")] += 1
norm = lambda s: re.sub(r"[^a-z0-9]", "", re.sub(r"\b(mine|mines|deposit|prospect|occurrences?|district|showing|gold|au|cu|pb|zn|fe|ag|ba|mn|w|sn|mo|u|lake|project)\b", "", (s or "").lower()))
NOT_SAME = {o["no"] for o in occ if o["name"] == "Silver Mine Pb Occurrence"}   # the name resembles Silvermine Yava, which is the Yava deposit
cand, close = collections.defaultdict(list), []
for o in occ:
    c.execute("""SELECT occurrence_id, name, comments, ST_Distance(geog, ST_SetSRID(ST_MakePoint(%s,%s),4326)::geography) d FROM core.occurrences WHERE is_active AND created_by <> %s AND position_accuracy IS NULL
        AND ST_DWithin(geog, ST_SetSRID(ST_MakePoint(%s,%s),4326)::geography, 2000) ORDER BY d LIMIT 8""", (o["lon"], o["lat"], TAG, o["lon"], o["lat"]))
    o["oid"] = None; a = norm(o["name"])
    for oid, n2, cm, d in c.fetchall():
        b = norm(n2); sim = bool(a and b and len(a) > 3 and len(b) > 3 and (difflib.SequenceMatcher(None, a, b).ratio() > .85 or a.startswith(b) or b.startswith(a)))
        c.execute("SELECT commodity_id FROM core.occurrence_commodities WHERE occurrence_id = %s AND is_active", (oid,)); have = {x[0] for x in c.fetchall()}
        if o["no"] not in NOT_SAME and have & set(o["cids"]) and (sim or d < 150): o.update(oid=oid, old=n2, oldc=cm, d=d, have=have); cand[oid].append(o); break
        if have & set(o["cids"]) and d < 1000: close.append((o["name"], "~", n2, round(d)))
for ls in cand.values():
    ls.sort(key=lambda o: (norm(o["name"]) != norm(o["old"]), o["d"]))
    for x in ls[1:]: x["oid"] = None
print("=== occurrences"); st["TOTAL"] = len(occ); st["matched to a site we already hold"] = sum(o["oid"] is not None for o in occ); st["new"] = st["TOTAL"] - st["matched to a site we already hold"]
for k in sorted(st): print(f"  {k:78s}{st[k]:>8,}")
print("  matches:", [(o["name"], "=", o["old"], round(o["d"])) for o in occ if o["oid"]])
print("  not matched but within 1 km, same commodity:", close)
print("  commodities:", collections.Counter(n for o in occ for n in o["names"]).most_common(25))

# ------------------------------------------------------------------ 2. drill holes + core samples
S = K.Source("CANADA_NS_DRILL", "canada_ns_drill", TAG, "NS_DCDH")
DT = {"Diamond": "DIAMOND", "Reverse Ci": "RC", "Percussion": "PERCUSSION", "Auger": "AUGER", "Rotary": "ROTARY", "Tricone": "ROTARY", "Core": "DIAMOND", "Winkie": "DIAMOND", "Pionjar": "PERCUSSION", "Churn": "PERCUSSION"}
for r in lay("dp003*/**/*.gdb", "d003nsdh_drillholes").itertuples():
    lat = lon = None
    if r.E_U83z20_m > 0:
        lat, lon = float(r.Lat_WGS84_dd), float(r.Log_wgs84_dd)
        if not inside(lat, lon): S.st["holes with a position outside Nova Scotia (position left empty)"] += 1; lat = lon = None
    else: S.st["holes with no position"] += 1
    depth = float(r.Depth_m) if 0 < r.Depth_m < 9000 else None
    dip = -float(r.Dip) if 0 < r.Dip <= 90 else None; az = float(r.Azimuth) if re.fullmatch(r"\d+(\.\d+)?", str(r.Azimuth).strip()) and float(r.Azimuth) <= 360 else None
    acc = re.match(r"(\d+)", str(r.XY_accuracy or "")); acc = float(acc.group(1)) if acc and int(acc.group(1)) > 0 else None
    yr = int(r.Year_) if 1850 < r.Year_ < 2027 else None; ty = t(r.Type_drill)
    if depth is None: S.st["holes with no depth"] += 1
    if acc and acc >= 200: S.st["holes placed only to 200 m or worse"] += 1
    com_ = "; ".join(x for x in [f"target {t(r.Trgt_comm)}" if t(r.Trgt_comm) else "", f"minerals {t(r.Mineral)}" if t(r.Mineral) else "", f"unit {t(r.Strat_Unit)}" if t(r.Strat_Unit) else "", f"{t(r.County)} County" if t(r.County) else "",
        f"report {t(r.Reference)}" if t(r.Reference) else "", "year only" if yr else "", f"overburden {r.OVB_m:g} m" if r.OVB_m > 0 else "", t(r.Notes) or "", f"position from {t(r.XY_source)}" if t(r.XY_source) else ""] if x)
    S.holes[str(r.DHID)] = [str(r.DHID), t(r.DH_name) or f"NS {r.DHID}", t(r.Location), t(r.Company), DT.get(ty, "UNKNOWN"), ty, t(r.Trgt_comm), f"{yr}-01-01" if yr else None, depth, az, dip,
        float(r.Collar_m) if 0 < r.Collar_m < 600 else None, lat, lon, r.E_U83z20_m or None, r.N_U83z20_m or None, "NAD83(CSRS) / UTM zone 20N (EPSG:2961)", acc, "approximate, from reports and maps",
        "core held" if r.CID_cnt > 0 else None, "Stellarton Core Library" if r.CID_cnt > 0 else None, com_]
S.packages = {"NS-DNR-XRF": ("Nova Scotia DNR core: XRF fusion majors (AGAT 11-320)", "T", "Whole-rock XRF, AGAT Laboratories 2024"), "NS-DNR-4A": ("Nova Scotia DNR core: four-acid ICP-OES/MS (AGAT 201-071)", "T", "Four-acid digestion; near total"),
    "NS-DNR-FUS": ("Nova Scotia DNR core: lithium borate fusion ICP-MS (AGAT 201-078)", "T", "Total, includes rare earths"), "NS-DNR-OL": ("Nova Scotia DNR core: over-limit reruns (AGAT 201-470, 201-063)", "T", "Reruns of values above range"),
    "NS-DNR-FA": ("Nova Scotia DNR core: gold fire assay (AGAT 202-052)", "T", "Fire assay"), "NS-DNR-HAL": ("Nova Scotia DNR core: trace halogens (ALS ME-HAL01)", "P", "Trace halogens in granites by ion chromatography or ICP-MS after pyrohydrolysis")}
PK = {"11-320": "NS-DNR-XRF", "201-071": "NS-DNR-4A", "201-078": "NS-DNR-FUS", "201-470": "NS-DNR-OL", "201-063": "NS-DNR-OL", "202-052": "NS-DNR-FA"}
UN = {"%": "%", "ppm": "ppm", "ppb": "ppb"}
loc = {str(r.sample_id): r for r in lay("dp550*/**/*.gdb", "d550nssm_sample_locations").itertuples()}
C550 = glob.glob(D + "dp550*/d550ns_core_sampling_ns/certificates")[0]


def core(sid, pkg, el, unit, v, cert):
    v = v.strip()
    if v == "": return
    if v == "IS": S.st["core results: insufficient sample (left out)"] += 1; return
    q = v[0] if v[0] in "<>" else None; x = float(v.lstrip("<> "))
    if el == "Sum": return
    if x <= 0 and el != "LOI": S.st["core results: zero or negative (left out)"] += 1; return
    S.results.append([sid, pkg, el, unit, x, x if q == "<" else None, x if q == ">" else None, q, cert, None, K.status(q, False)])


for f in glob.glob(C550 + "/*.csv"):
    L = list(csv.reader(open(f, encoding="utf-8", errors="replace"))); cert = os.path.basename(f)[:9]; i = next(i for i, r in enumerate(L) if r and r[0] == "Method")
    for r in L[i + 3:]:
        if r and r[0] in loc:
            for m, e, u, v in zip(L[i][1:], L[i + 1][1:], L[i + 2][1:], r[1:]):
                if m in PK: core(r[0], PK[m], "LOI" if e.startswith("LOI") else e.strip(), UN[u.strip()], v, cert)
for f in glob.glob(C550 + "/trace*/*.csv"):
    L = list(csv.reader(open(f, encoding="utf-8", errors="replace"))); i = next(i for i, r in enumerate(L) if r and r[0] == "SAMPLE")
    for r in L[i + 2:]:
        if r and r[0].strip() in loc:
            for e, u, v in zip(L[i][1:], L[i + 1][1:], r[1:]):
                if e.strip() in ("I", "Br", "F", "Cl"): core(r[0].strip(), "NS-DNR-HAL", e.strip(), UN[u.strip()], v, os.path.basename(f)[:-4])
for sid, r in loc.items():
    a, b = (float(x) if re.fullmatch(r"\d+(\.\d+)?", str(x).strip()) else None for x in (r.from_m, r.to_m))
    if a is not None and b is not None and b < a: S.st["core samples with reversed depths (swapped)"] += 1; a, b = b, a
    S.samples[sid] = [sid, "CORE_QUARTER" if "uarter" in str(r.samp_type) else "CORE_HALF" if "alf" in str(r.samp_type) else "CORE_SAMPLE", t(r.samp_type), float(r.LAT_dd), float(r.LON_dd), sid, sid,
        "; ".join(x for x in ["DP ME 550", f"group {r.geochem_gp}", f"mineralisation {t(r.samp_min)}" if t(r.samp_min) else "", t(r.location) or ""] if x), "DRILLHOLE_INTERVAL", a, b, str(r.samp_date)[:10] if str(r.samp_date)[:2] == "20" else None, str(r.DHID)]
K.report(c, S)

# ------------------------------------------------------------------ 3. rock analyses of the occurrence database
M = K.Source("CANADA_NS_MODB", "canada_ns_modb", TAG, "NS_MODB_SAMPLE")
AN = {"Fe2O3T": "FETO3", "H2O+": "H2O", "H2O-": "Moisture"}
FAM = {"ICP": ("ICP", "P"), "ICP MS": ("ICPMS", "P"), "ICP OES": ("ICPOES", "P"), "AA": ("AA", "P"), "Fus-XRF": ("FUSXRF", "T"), "FUS-ISE": ("FUSISE", "T"), "INAA": ("INAA", "T"), "assay": ("ASSAY", "T"), "PP-XRF": ("PPXRF", "T"), "pXRF": ("PXRF", "P")}
an_, sm = lay(MO, "ANALYSES"), lay(MO, "SAMPLE"); by = {o["no"]: o for o in occ}
ROCK = {"Grab": "ROCK_GRAB", "Chip": "ROCK_CHIP", "Channel": "CHANNEL_SAMPLE", "Drill Core": "CORE_SAMPLE", "Float": "ROCK_FLOAT", "Boulder": "ROCK_FLOAT", "Composite": "ROCK_COMPOSITE"}
modb_occ = {}
for r in sm.itertuples():
    k = r.u_smpl_id.strip()
    if r.EASTING is None or r.EASTING != r.EASTING: M.st["samples left out: no position"] += 1; continue
    lon, lat = back.transform(float(r.EASTING), float(r.NORTHING))
    if not inside(lat, lon): M.st["samples left out: position outside Nova Scotia"] += 1; continue
    M.samples[k] = [k, ROCK.get((r.SAM_TYPE or "").strip(), "ROCK_SAMPLE"), t(r.SAM_TYPE), lat, lon, t(r.SAMPLE_ID), t(r.SAMPLE_ID), "; ".join(x for x in [f"occurrence {r.OCC_NUMBER.strip()}", t(r.ROC_TYPE), t(r.SAMP_DESC)] if x)[:900],
        "SURFACE" if r.SAM_TYPE != "Drill Core" else "DRILLHOLE_INTERVAL", None, None, None, None]; modb_occ[k] = r.OCC_NUMBER.strip()
seen = set()
for r in an_.itertuples():
    k, e, u = r.u_smpl_id.strip(), r.ELEMENT.strip(), {"ppm": "ppm", "ppb": "ppb", "wt.%": "%"}.get(r.UNIT)
    if k not in M.samples: M.st["results left out: sample has no usable position"] += 1; continue
    if e in ("CaSO4", "CaSO4(2H2O)", "NaCl", "CaCO3") or r.METHOD == "formula": M.st["results left out: calculated or mineral percentage"] += 1; continue
    if u is None: M.st["results left out: no unit, or ounces per ton that cannot be right"] += 1; continue
    x = float("%.6g" % r.CONCEN)
    if x <= 0: M.st["results left out: zero"] += 1; continue
    kk = (k, e, r.METHOD, u, x)
    if kk in seen: M.st["results left out: exact repeat"] += 1; continue
    seen.add(kk); e = AN.get(e, e); q = r.QUALIFIER if r.QUALIFIER in ("<", ">") else None; f, b = FAM.get(r.METHOD, ("UNK", "P")); pk = "NS-MODB-" + f
    M.packages[pk] = (f"Nova Scotia occurrence database: {r.METHOD if f != 'UNK' else 'method not given'}", b, "As recorded in DP ME 2; digestion not stated")
    pct = x * {"%": 1, "ppm": 1e-4, "ppb": 1e-7}[u]; why = None
    if pct > min(LIM.get(e, 100), {"F": 48.7, "Ba": 58.9, "Sr": 60, "Zn": 67.1}.get(e, 100)): why = "impossible as given: probably a unit error in the source"
    elif u == "%" and e in ("Yb", "B", "Nb"): why = "percent given for a trace element: probably ppm"
    elif e == "Sn" and pct > 50 or e == "Cu" and u == "%" and pct > 40 or e == "In" and x > 1000: why = "extreme value, unit not confirmed"
    M.results.append([k, pk, e, u, x, x if q == "<" else None, x if q == ">" else None, q, t(r.LAB), why, K.status(q, why)])
    if why: M.st["flagged: " + why] += 1
K.report(c, M)
if MODE == "--dry": print("\nDRY RUN: nothing written"); con.close(); sys.exit()

# ------------------------------------------------------------------ write
c.execute("SELECT jurisdiction_id FROM core.jurisdictions WHERE name = 'Nova Scotia' AND level = 'STATE_PROVINCE'"); J = c.fetchone()[0]
with open(BACKUP, "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh); w.writerow(["occurrence_id", "comments"]); w.writerows([o["oid"], o["oldc"] or ""] for o in occ if o["oid"])
for o in occ:
    if o["oid"]:
        c.execute("UPDATE core.occurrences SET comments = coalesce(comments || ' | ', '') || %s, modified_by = %s, modified_date = now() WHERE occurrence_id = %s", (o["facts"], TAG, o["oid"]))
    else:
        c.execute("""INSERT INTO core.occurrences (name, is_deposit, jurisdiction_id, geom, status, size_category, comments, is_active, created_by, created_date)
            VALUES (%s,%s,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326),%s,'UNKNOWN',%s,true,%s,now()) RETURNING occurrence_id""", (o["name"][:300], o["dep"], J, o["lon"], o["lat"], o["status"], o["facts"], TAG)); o["new"] = c.fetchone()[0]
    oid = o["oid"] or o["new"]; o["id"] = oid
    for i, cid in enumerate(o["cids"]):
        if o["oid"] and cid in o["have"]: continue
        c.execute("INSERT INTO core.occurrence_commodities (occurrence_id, commodity_id, commodity_role, is_active, created_by) VALUES (%s,%s,%s,true,%s)", (oid, cid, "PRIMARY" if i == 0 and not o["oid"] else "SECONDARY", TAG))
    c.execute("INSERT INTO core.external_ids (entity_type, entity_id, source_system, source_id, match_confidence, created_by) VALUES ('OCCURRENCE',%s,'CANADA_NS_MODB',%s,%s,%s)", (oid, o["no"], "MEDIUM" if o["oid"] else "EXACT", TAG))
K.load(c, S, "values and limits from laboratory certificates; insufficient-sample results left out")
K.load(c, M, "qualifiers as recorded; impossible percentages SUSPECT")
c.execute("CREATE TEMP TABLE mo_s (k text, oid int) ON COMMIT DROP")
from psycopg2.extras import execute_values
execute_values(c, "INSERT INTO mo_s VALUES %s", [(k, by[n]["id"]) for k, n in modb_occ.items() if n in by and k in M.samples])
c.execute("UPDATE geochem.samples s SET occurrence_id = m.oid FROM mo_s m JOIN core.external_ids x ON x.source_id = m.k AND x.source_system = 'NS_MODB_SAMPLE' AND x.entity_type = 'SAMPLE' WHERE s.sample_id = x.entity_id"); print("samples tied to their occurrence", c.rowcount)
L = ("Open Government Licence - Nova Scotia", "https://support.novascotia.ca/services/open-data-portal-licence", "Contains information licensed under the Open Government Licence – Nova Scotia (Nova Scotia Department of Natural Resources); reformatted and quality-flagged by Interzona.", "Cleared: licence file in each download package; commercial use allowed")
K.credit(c, TAG, "CANADA_NS_MODB", "Nova Scotia Department of Natural Resources", "Nova Scotia Mineral Occurrence Database, DP ME 2, version 13 (2026)", *L, "Sites extracted May 2025; one position kept per occurrence number; construction materials and coal left out; rock analyses of mixed age and method", D)
K.credit(c, TAG, "CANADA_NS_DRILL", "Nova Scotia Department of Natural Resources", "Nova Scotia Drillhole Database, DP ME 3, version 6 (2023), and drill core geochemistry, DP ME 550 (2025)", *L, "Hole positions are approximate; only 99 holes have assays; dates are years; dips stored negative downwards", D)
con.commit(); print("LOADED", TAG); con.close()
