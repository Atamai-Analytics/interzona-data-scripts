"""Geological Survey Ireland (GSI) minerals data -> interzona_cm, 5 Dec 2026.

Sources (downloaded 2026-12-05 to D:/CriticalMineralsDB/Europe/Ireland_GSI_20261205; both zips carry GSI_Licence_CC_BY_40.txt = CC BY 4.0;
evidence D:/CriticalMineralsDB/Documents/Licence_Evidence/Ireland_GSI_20261205/EVIDENCE.md):
  1. Mineral Localities (IE_GSI_Mineral_Locations_IE26_ITM): 7,252 rows = 5,071 localities (one row per mineral, same point) -> core.occurrences.
     Only localities with at least one metal or industrial mineral are loaded (MAP below); construction materials, rocks and fuels (limestone,
     sand and gravel, dimension stone, coal, clay ...) are left out, as in the NGU / MIN4EU loads. All minerals recorded are listed in comments.
     Name = townland + minerals, e.g. "Gortdrum (copper, malachite)". Status: notes describing a disused / old / abandoned mine or workings ->
     PAST_PRODUCER, otherwise OCCURRENCE. Matching (NGU rule): an existing active occurrence (not from this load) within 150 m, or with a similar
     name within 2 km -> ATTACH (external id, missing commodities as SECONDARY, GSI facts appended to comments; originals backed up to CSV for
     --undo); each existing occurrence takes at most one locality.
  2. Mineral Exploration Boreholes 1:50,000 (IE_GSI_Mineral_Exploration_Boreholes_50K_IE26_ITM): 15,055 rows, one per scanned document in GSI's
     Open File; grouped by (BH_ID, ITM x, y) into one hole each (~10,012) -> drilling.drillholes, collars only (no assays). Document links
     (Goldmine, scanned company logs/maps/reports) are kept as links in comments; the documents themselves are not loaded.
     Dip 0 (1,138 holes) is treated as not recorded -> NULL; azimuth NULL for vertical holes; length 0 -> NULL; year 0 -> NULL.
Usage: python load_gsi_ireland_minerals_20261205.py [--dry | --undo]
"""
import collections, csv, difflib, os, re, sys, time
import psycopg2, pyogrio
from psycopg2.extras import execute_values
from pyproj import Transformer

DRY, UNDO = "--dry" in sys.argv, "--undo" in sys.argv
TAG = "gsi_ireland_minerals_20261205"
SRC_OCC, SRC_BH = "IRELAND_GSI_MINLOC", "IRELAND_GSI_EXPL_BOREHOLES"
HERE = os.path.dirname(os.path.abspath(__file__))
D = "D:/CriticalMineralsDB/Europe/Ireland_GSI_20261205/extracted"
BACKUP = os.path.join(HERE, "gsi_minloc_attach_backup_20261205.csv")
CREDIT = "Contains Irish Public Sector Data (Geological Survey Ireland) licensed under a Creative Commons Attribution 4.0 International (CC BY 4.0) licence."
ENV = {}
for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
    l = l.strip()
    if l and not l.startswith("#") and "=" in l:
        k, v = l.split("=", 1); ENV[k.strip()] = v.strip().strip('"').strip("'")


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"],
                     password=ENV["LITHODAT_DB_PASSWORD"], keepalives=1, keepalives_idle=60, keepalives_interval=15, keepalives_count=4)
c = g.cursor(); c.execute("SET statement_timeout = 0")

if UNDO:
    c.execute("DELETE FROM drilling.drillholes WHERE created_by = %s", (TAG,)); log("drill holes deleted", c.rowcount)
    if os.path.exists(BACKUP):
        n = 0
        for r in csv.DictReader(open(BACKUP, encoding="utf-8")):
            c.execute("UPDATE core.occurrences SET comments = %s, modified_by = %s, modified_date = now() WHERE occurrence_id = %s AND modified_by = %s",
                      (r["comments"] or None, TAG + "_undo", int(r["occurrence_id"]), TAG)); n += c.rowcount
        log("attached comments restored", n)
    c.execute("DELETE FROM core.occurrence_commodities WHERE created_by = %s", (TAG,)); log("occurrence commodities deleted", c.rowcount)
    c.execute("DELETE FROM core.external_ids WHERE created_by = %s", (TAG,)); log("external ids deleted", c.rowcount)
    c.execute("DELETE FROM core.occurrences WHERE created_by = %s", (TAG,)); log("occurrences deleted", c.rowcount)
    c.execute("DELETE FROM core.data_sources WHERE created_by = %s", (TAG,)); log("data sources deleted", c.rowcount)
    g.commit(); log("UNDONE"); sys.exit()

# ---------------------------------------------------------------- 1. mineral localities
# GSI mineral name (lower case) -> core.commodities names; anything not here is a rock / construction material / fuel and does not qualify
MAP = {
    "copper": ["Cu"], "chalcopyrite": ["Cu"], "malachite": ["Cu"], "azurite": ["Cu"], "bornite": ["Cu"], "chalcocite": ["Cu"], "copper ore": ["Cu"],
    "tennanite": ["Cu"], "iron": ["Fe"], "haematite": ["Fe"], "magnetite": ["Fe"], "siderite": ["Fe"], "ironstone": ["Fe"], "limonite": ["Fe"],
    "specularite": ["Fe"], "ochre": ["Fe"], "lead": ["Pb"], "galena": ["Pb"], "zinc": ["Zn"], "sphalerite": ["Zn"], "gold": ["Au"], "silver": ["Ag"],
    "uranium": ["U"], "uraninite": ["U"], "pitchblende": ["U"], "autunite": ["U"], "rutherfordine": ["U"], "molybdenum": ["Mo"], "tungsten": ["W"],
    "scheelite": ["W"], "wolfram": ["W"], "mangenese": ["Mn"], "tin": ["Sn"], "cobolt": ["Co"], "antimony": ["Sb"], "chromite": ["Cr"],
    "nickel": ["Ni"], "mercury": ["Hg"], "platinum": ["Pt"], "palladium": ["Pd"], "tantalum": ["Ta"], "lithium": ["Li"], "beryllium": ["Be"],
    "beryl": ["Beryl", "Be"], "arsenopyrite": ["As"], "ilmenite": ["Ilmenite", "Ti"], "pyrite": ["Pyrite"], "pyrrhotite": ["Pyrite"],
    "sulphur": ["S"], "barytes": ["Baryte"], "fluorspar": ["Fluorite"], "talc, steatite, soapstone, pyrophyllite": ["Talc"],
    "graphite": ["Graphite"], "gypsum": ["Gypsum"], "anhydrite": ["Anhydrite"], "phosphate": ["Phosphate Rock"], "feldspar": ["Feldspar"],
    "mica": ["Mica"], "asbestos": ["Asbestos"], "kyanite": ["Kyanite"], "sillimanite": ["Sillimanite"], "andalusite": ["Andalusite"],
    "garnet": ["Garnet"], "wollastonite": ["Wollastonite"], "magnesite": ["MgCO3"], "diatomite": ["Diatomite"], "kaolin": ["Kaolin"],
    "clay, china, kaolinite": ["Kaolin"], "quartz": ["Quartz"], "silica": ["Quartz"], "sand, silica": ["Silica Sand"],
}
PAST = re.compile(r"\b(disused|old|abandoned|former|historic(al)?|worked[- ]out)\b(\W+\w+){0,4}?\W+(mine|mines|workings|adits?|shafts?)\b", re.I)
STOP = r"\b(mine|mines|townland|td|upper|lower|north|south|east|west|more|beg)\b"


def norm(s):
    s = re.sub(STOP, "", (s or "").lower())
    return re.sub(r"[^a-z0-9]", "", s)


to_wgs = Transformer.from_crs(2157, 4326, always_xy=True)
loc = pyogrio.read_dataframe(D + "/IE_GSI_Mineral_Locations_IE26_ITM/IE_GSI_Mineral_Locations_IE26_ITM.shp")
c.execute("SELECT lower(commodity_name), commodity_id FROM core.commodities"); GN = dict(c.fetchall())
for v in MAP.values():
    for nm in v: assert nm.lower() in GN, nm
c.execute("SELECT jurisdiction_id FROM core.jurisdictions WHERE level = 'COUNTRY' AND name = 'Ireland'"); IRL = c.fetchone()[0]
c.execute("SELECT count(*) FROM core.external_ids WHERE source_system = %s", (SRC_OCC,)); assert c.fetchone()[0] == 0, "localities already loaded"
c.execute("SELECT count(*) FROM drilling.drillholes WHERE source_system = %s", (SRC_BH,)); assert c.fetchone()[0] == 0, "boreholes already loaded"

locs, stats = [], collections.Counter()
for no, grp in loc.groupby("MINLOCNO"):
    minerals = [str(m).strip().lower() for m in grp["MINERAL"] if m and str(m).strip()]
    minerals = list(dict.fromkeys(minerals))
    cnames = []
    for m in minerals:
        for nm in MAP.get(m, []):
            if nm not in cnames: cnames.append(nm)
    if not cnames:
        stats["locality skipped (rock / construction / fuel only)"] += 1; continue
    r0 = grp.iloc[0]
    x, y = r0.geometry.x, r0.geometry.y
    lon, lat = to_wgs.transform(x, y)
    notes = " ".join(str(v).strip() for v in [r0.get("NOTES1"), r0.get("NOTES2"), r0.get("NOTES3"), r0.get("NOTES4")] if v and str(v).strip() and str(v) != "None")
    notes = re.sub(r"\s+", " ", notes)
    town = (r0["TOWNLAND"] or "").strip().title() or f"GSI locality {int(no)}"
    shown = [m for m in minerals if m in MAP][:4]
    name = f"{town} ({', '.join(shown)})"
    desc = sorted({str(d) for d in grp["DESCRIPTIO"] if d})
    status = "PAST_PRODUCER" if PAST.search(notes) else "OCCURRENCE"
    facts = (f"GSI mineral locality {int(no)}: minerals recorded {', '.join(minerals)}" + (f" ({'/'.join(desc)})" if desc else "")
             + f"; townland {town}, Co. {r0['COUNTY_NAM']}" + (f"; GSI notes: {notes}" if notes else "")
             + "; GSI position accuracy is under 10 m for over half the localities and under 100 m for most. Source: " + CREDIT)
    locs.append(dict(no=int(no), name=name[:300], town=town, lon=lon, lat=lat, x=x, y=y, cids=[GN[n.lower()] for n in cnames], cnames=cnames,
                     status=status, facts=facts))
    stats[f"locality {status}"] += 1
log("localities", loc["MINLOCNO"].nunique(), "| to load", len(locs), "|", dict(stats))
for l in locs:
    assert -10.8 < l["lon"] < -5.8 and 51.2 < l["lat"] < 55.5, (l["no"], l["lon"], l["lat"])


def match(l):
    c.execute("""SELECT occurrence_id, name, comments, ST_Distance(geog, ST_SetSRID(ST_MakePoint(%s,%s),4326)::geography) d FROM core.occurrences
                 WHERE is_active AND created_by <> %s AND ST_DWithin(geog, ST_SetSRID(ST_MakePoint(%s,%s),4326)::geography, 2000) ORDER BY d LIMIT 8""",
              (l["lon"], l["lat"], TAG, l["lon"], l["lat"]))
    near = c.fetchall(); nm = norm(l["town"])
    for oid, n2, com, d in near:
        if d < 150: return oid, n2, com, round(d), "within 150 m"
        n2n = norm(n2)
        if nm and n2n and len(nm) > 3 and (difflib.SequenceMatcher(None, nm, n2n).ratio() > 0.85 or (len(n2n) > 4 and (nm == n2n or n2n.startswith(nm) or nm.startswith(n2n)))):
            return oid, n2, com, round(d), "similar name within 2 km"
    return None, (near[0][1] if near else None), None, (round(near[0][3]) if near else None), None


cand = {}
for l in locs:
    l["oid"], l["near"], l["near_com"], l["dist"], l["why"] = match(l)
    if l["oid"]: cand.setdefault(l["oid"], []).append(l)
for oid, ls in cand.items():
    ls.sort(key=lambda l: (norm(l["town"]) != norm(l["near"]), l["dist"]))
    for extra in ls[1:]:
        extra["oid"] = None; stats["lost a contested match"] += 1

logrows, ext, backup = [], [], []
for l in locs:
    if l["oid"]:
        act, oid = "ATTACH", l["oid"]
        backup.append((oid, l["near_com"] or ""))
        c.execute("SELECT commodity_id FROM core.occurrence_commodities WHERE occurrence_id = %s AND is_active", (oid,)); have = {x[0] for x in c.fetchall()}
        for cid in l["cids"]:
            if cid not in have:
                c.execute("INSERT INTO core.occurrence_commodities (occurrence_id, commodity_id, commodity_role, is_active, created_by) VALUES (%s,%s,'SECONDARY',true,%s)", (oid, cid, TAG))
        c.execute("UPDATE core.occurrences SET comments = coalesce(comments || ' | ', '') || %s, modified_by = %s, modified_date = now() WHERE occurrence_id = %s",
                  (l["facts"], TAG, oid))
    else:
        act = "NEW"
        c.execute("""INSERT INTO core.occurrences (name, is_deposit, jurisdiction_id, geom, status, size_category, comments, is_active, created_by, created_date)
                     VALUES (%s,false,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326),%s,'UNKNOWN',%s,true,%s,now()) RETURNING occurrence_id""",
                  (l["name"], IRL, float(l["lon"]), float(l["lat"]), l["status"], l["facts"], TAG))
        oid = c.fetchone()[0]
        for i, cid in enumerate(l["cids"]):
            c.execute("INSERT INTO core.occurrence_commodities (occurrence_id, commodity_id, commodity_role, is_active, created_by) VALUES (%s,%s,%s,true,%s)",
                      (oid, cid, "PRIMARY" if i == 0 else "SECONDARY", TAG))
    stats[act] += 1
    ext.append(("OCCURRENCE", oid, SRC_OCC, f"MINLOCNO:{l['no']}", "MEDIUM" if act == "ATTACH" else "EXACT", TAG))
    logrows.append([act, l["no"], l["name"], "/".join(l["cnames"]), l["status"], oid, l["near"], l["dist"], l["why"]])
execute_values(c, "INSERT INTO core.external_ids (entity_type, entity_id, source_system, source_id, match_confidence, created_by) VALUES %s ON CONFLICT DO NOTHING", ext, page_size=2000)
with open(os.path.join(HERE, f"gsi_minloc_load_log_20261205{'_DRY' if DRY else ''}.csv"), "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh); w.writerow(["action", "minlocno", "name", "commodities", "status", "occurrence_id", "nearest_existing", "distance_m", "match_reason"]); w.writerows(logrows)
if not DRY:
    with open(BACKUP, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow(["occurrence_id", "comments"]); w.writerows(backup)
log("localities:", {k: v for k, v in stats.items() if not k.startswith("locality")})

# ---------------------------------------------------------------- 2. exploration boreholes
bh = pyogrio.read_dataframe(D + "/IE_GSI_Mineral_Exploration_Boreholes_50K_IE26_ITM/IE_GSI_Mineral_Exploration_Boreholes_50K_IE26_ITM.shp")
holes = collections.OrderedDict()
for _, r in bh.iterrows():   # the 'First' row of each hole is picked below
    key = (str(r.BH_ID).strip(), round(float(r.X_ITM)), round(float(r.Y_ITM)))
    holes.setdefault(key, []).append(r)
c.execute("SELECT drill_type_id FROM geochem.drill_types WHERE drill_type_code = 'UNKNOWN'"); UNK = c.fetchone()[0]


def s(v):
    return None if v is None or (isinstance(v, float) and v != v) or str(v).strip() in ("", "None") else str(v).strip()


recs, bstats = [], collections.Counter()
for key, rows in holes.items():
    rows.sort(key=lambda r: (r.FIRST_OCC != "First", str(r.OF_REC_ID)))
    r = rows[0]
    if r.FIRST_OCC != "First": bstats["hole with no 'First' row (first document used)"] += 1
    x, y = float(r.X_ITM), float(r.Y_ITM)
    lon, lat = to_wgs.transform(x, y)
    if not (-10.8 < lon < -5.8 and 51.2 < lat < 55.5):
        bstats["outside Ireland box, skipped"] += 1; continue
    dip = float(r.BH_DIP_DEG) if s(r.BH_DIP_DEG) else None
    dipnote = None
    if dip == 0: dip, dipnote = None, "GSI dip 0 (taken as not recorded)"; bstats["dip 0 -> NULL"] += 1
    az = float(r.BH_AZI_DEG) if s(r.BH_AZI_DEG) is not None else None
    if dip is None or dip == -90: az = None
    depth = float(r.BH_LEN_M) if s(r.BH_LEN_M) and float(r.BH_LEN_M) > 0 else None
    if depth is None: bstats["no length"] += 1
    yr = int(r.DRILL_YEAR) if s(r.DRILL_YEAR) and int(r.DRILL_YEAR) > 1900 else None
    core = any(str(x.CORE_AVAIL) == "Yes" for x in rows)
    store_ids = sorted({s(x.CORESTORID) for x in rows if s(x.CORESTORID)})
    docs = []
    for x_ in rows:
        if s(x_.BH_DOC_URL) or s(x_.BH_DOC_DES):
            docs.append(f"{s(x_.BH_DOC_TYP) or 'document'}: {s(x_.BH_DOC_DES) or ''}".strip(": ") + (f" <{s(x_.BH_DOC_URL)}>" if s(x_.BH_DOC_URL) else ""))
    pls = sorted({p.strip() for x_ in rows for p in str(s(x_.RETIREDPLS) or "").split(",") if p.strip()})
    town = (s(r.TOWNLAND) or "").title() or None
    parts = [f"Source: Geological Survey Ireland, Mineral Exploration Boreholes (Open File, 1957-2002). {CREDIT}",
             f"GSI Open File record {r.OF_REC_ID}", f"County {s(r.COUNTY)}" if s(r.COUNTY) else None, f"Townland {town}" if town else None,
             f"Drill year {yr}" if yr else None, f"Retired prospecting licence(s) {', '.join(pls)}" if pls else None,
             f"Earlier hole ids {s(r.OLD_BH_IDS)}" if s(r.OLD_BH_IDS) else None, f"EMD id {s(r.EMD_ID)}" if s(r.EMD_ID) else None,
             f"Coordinate source: {s(r.XY_SOURCE)}" if s(r.XY_SOURCE) else None, dipnote,
             f"{len(docs)} scanned document(s) in GSI Goldmine (company records, not loaded): " + " ; ".join(docs[:6]) + (" ; ..." if len(docs) > 6 else "") if docs else None]
    recs.append((SRC_BH, str(r.OF_REC_ID)[:60], key[0][:100], town, None, "mineral exploration drill hole (GSI Open File; type not recorded)",
                 f"{yr}-01-01" if yr else None, depth, az, dip, None, lat, lon, f"SRID=4326;POINT({lon} {lat})", f"SRID=4326;POINT({lon} {lat})",
                 x, y, "Irish Transverse Mercator (EPSG:2157)", None, s(r.XY_SOURCE), None,
                 ("core kept at GSI core store" + (f" ({', '.join(store_ids)})" if store_ids else "")) if core else "no core recorded at GSI",
                 "Geological Survey Ireland core store" if core else None, "; ".join(p for p in parts if p)))
    bstats["with core at GSI"] += core
log("boreholes: rows", len(bh), "| holes", len(holes), "| to load", len(recs), "|", dict(bstats))
dupid = collections.Counter(r[1] for r in recs); assert max(dupid.values()) == 1, "duplicate source ids"
execute_values(c, """INSERT INTO drilling.drillholes (source_system, source_hole_id, hole_name, prospect, company, drill_type_local, date_drilled, total_depth_m,
                     azimuth_deg, dip_deg, collar_elevation_m, lat, lon, geom, geog, original_x, original_y, original_crs, position_accuracy_m, position_method,
                     collared_underground, core_status, core_store_location, comments, drill_type_id, is_active, created_by, created_date) VALUES %s""",
               recs, template=f"(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,ST_GeomFromEWKT(%s),ST_GeomFromEWKT(%s)::geography,%s,%s,%s,%s,%s,%s,%s,%s,%s,{UNK},true,'{TAG}',now())",
               page_size=2000)

# ---------------------------------------------------------------- data sources
for src, name, cav in [
    (SRC_OCC, "Mineral Localities Ireland (ROI) ITM (IE_GSI_Mineral_Locations_IE26_ITM)",
     "Localities with metals or industrial minerals only (construction materials, rocks and fuels left out). Mostly small showings and old workings; "
     "status PAST_PRODUCER only where GSI notes describe a disused / old mine or workings. Position under 10 m for over half, under 100 m for most."),
    (SRC_BH, "Mineral Exploration Boreholes 1:50,000 Ireland (ROI) ITM (IE_GSI_Mineral_Exploration_Boreholes_50K_IE26_ITM)",
     "Collars of holes drilled 1957-2002 and submitted to GSI's Open File by exploration companies; no assays. One record per hole (GSI lists one row per "
     "scanned document). Drill type not recorded; dip 0 treated as not recorded; positions from the iCRAG database, manual georeferencing or GSI databases. "
     "Linked scanned logs/maps/reports are company records and are not loaded (links only)."),
]:
    c.execute("""INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required, attribution_text, is_loaded,
                 licence_status, caveats, evidence_location, evidence_date, is_active, created_by, created_date)
                 VALUES (%s,'Geological Survey Ireland (GSI)',%s,'CC BY 4.0','https://creativecommons.org/licenses/by/4.0/',true,%s,true,%s,%s,%s,'2026-12-05',true,%s,now())
                 ON CONFLICT DO NOTHING""",
              (src, name, CREDIT, "Cleared: GSI_Licence_CC_BY_40.txt in the download zip and the GSI data licence statement (gsi.ie/data-and-maps) - checked 2026-12-05.",
               cav, "D:/CriticalMineralsDB/Documents/Licence_Evidence/Ireland_GSI_20261205/EVIDENCE.md", TAG))

# ---------------------------------------------------------------- checks
c.execute("SELECT count(*), count(*) FILTER (WHERE status = 'PAST_PRODUCER') FROM core.occurrences WHERE created_by = %s", (TAG,)); log("new occurrences / past producers", c.fetchone())
c.execute("""SELECT cm.commodity_name, count(*) FROM core.occurrence_commodities oc JOIN core.commodities cm USING (commodity_id)
             WHERE oc.created_by = %s AND oc.commodity_role = 'PRIMARY' GROUP BY 1 ORDER BY 2 DESC LIMIT 12""", (TAG,)); log("primary commodities (new)", c.fetchall())
c.execute("""SELECT count(*), count(dip_deg), count(azimuth_deg), count(total_depth_m), round(sum(total_depth_m)), count(date_drilled), min(date_drilled), max(date_drilled),
             count(core_store_location) FROM drilling.drillholes WHERE created_by = %s""", (TAG,))
log("holes, dip, azimuth, depth, sum m, dated, first, last, core at GSI", c.fetchone())
c.execute("SELECT count(*) FROM drilling.drillholes WHERE created_by = %s AND NOT ST_Equals(geom, geog::geometry)", (TAG,)); log("geom/geog mismatch (must be 0)", c.fetchone()[0])
if DRY:
    g.rollback(); log("DRY RUN - rolled back")
else:
    g.commit(); log("COMMITTED")
