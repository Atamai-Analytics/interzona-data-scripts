"""Filtered load of the BGS Borehole Index (Single Onshore Borehole Index, snapshot 14 Oct 2026) into drilling.drillholes (2026-12-20).

Source: D:/CriticalMineralsDB/UK/sobi-borehole.zip (extracted to sobi_borehole_unz/): 1,354,141 GB onshore boreholes, British National Grid.
Licence: Open Government Licence, credit "Contains British Geological Survey materials (c) UKRI 2026" (readme in the zip).
The index holds name, registration number, grid position, start height, length, date and a confidential flag - no purpose, geology or assays.
88% of holes are under 30 m (site investigation), so only holes likely to be mineral exploration are loaded (collars only):
  rule SITE  - name matches a curated mineral site / hole series (SITES below; grid-square guard where a word is also a place or street name;
               no road/school/council etc. names; place-name sites need >= 30 m or no recorded length)
  rule SWSX  - Cornwall and Devon (100 km squares SW, SX) and at least 100 m long (tin, tungsten, copper, lithium-brine/geothermal country)
  rule NEAR  - at least 50 m long and within 2 km of a well-located UK metal / industrial-mineral deposit or mine (not a town centroid,
               not a Minerals Yearbook plant/refinery/smelter)
Never loaded: shafts, mine plans, adits, pits and '(FILE)' records (not boreholes). Holes are linked to the nearest such deposit or mine
within 1 km (occurrence_link_method 'bgs_nearest_1km'). Positions: BNG -> WGS84 with pyproj (Helmert; a few metres).
Usage: python load_bgs_borehole_index_20261220.py --preview | --dry | (no flag = apply) | --undo
"""
import sys, re, csv, struct, math, collections, psycopg2
from pathlib import Path
from psycopg2.extras import execute_values
from pyproj import Transformer

PREVIEW, DRY, UNDO = "--preview" in sys.argv, "--dry" in sys.argv, "--undo" in sys.argv
TAG, SRC = "bgs_borehole_index_20261220", "UK_BGS_BOREHOLE_INDEX"
HERE = Path(__file__).resolve().parent
DBF = "D:/CriticalMineralsDB/UK/sobi_borehole_unz/borehole.dbf"
REVIEW = HERE / "bgs_borehole_index_review_20261220.csv"
CREDIT = "Contains British Geological Survey materials (c) UKRI 2026"
ENV = {k.strip(): v.strip().strip('"').strip("'") for k, v in (l.split("=", 1) for l in (HERE.parent / ".env").read_text(encoding="utf-8").splitlines()
                                                                 if "=" in l and not l.startswith("#"))}

# (label, name regex, allowed 100 km grid squares or None)
SITES = [
    ("Redmoor (Sn-W, Cornwall)", r"\bREDMOOR\b", ("SX",)), ("South Crofty (Sn, Cornwall)", r"\bCROFTY\b", None),
    ("Hemerdon / Drakelands (W-Sn, Devon)", r"HEMERDON|DRAKELANDS", None), ("Wheal workings (Cornwall/Devon)", r"\bWHEAL\b", ("SW", "SX")),
    ("United Downs geothermal (Li brine)", r"UNITED DOWNS", None), ("Rosemanowes geothermal (Cornwall)", r"ROSEMANOWES", None),
    ("Parys Mountain (Cu-Pb-Zn, Anglesey)", r"\bPARYS\b", ("SH",)), ("Coed-y-Brenin (porphyry Cu, Wales)", r"COED.?Y.?BRENIN", None),
    ("Dolgellau gold belt (Wales)", r"GWYNFYNYDD|CLOGAU|DOLAUCOTHI", None), ("Halkyn / Minera (Pb-Zn, Wales)", r"\bHALKYN\b|MINERA MINES|\bMINERA\b", ("SJ",)),
    ("Cononish (Au, Scotland)", r"CONONISH", None), ("Glendinning (Sb, Scotland)", r"GLENDINNING", ("NY", "NT")),
    ("Leadhills / Wanlockhead (Pb-Zn)", r"LEADHILLS|WANLOCKHEAD", None), ("Foss / Duntanlich baryte (Scotland)", r"\bFOSS\b|DUNTANLICH", ("NN",)),
    ("North Pennines Pb-Zn-F (Rookhope, Nenthead, Allenheads)", r"ROOKHOPE|NENTHEAD|ALLENHEADS|SCORDALE|GROVE RAKE|FRAZERS HUSH", None),
    ("Weardale fluorspar", r"WEARDALE(?!.*\bRDC\b)", ("NY",)), ("Greenhow (Pb, Yorkshire)", r"GREENHOW", ("SE",)),
    ("Derbyshire fluorspar", r"MILLDAM|LADYWASH|SALLET HOLE|CAVENDISH MILL|LONGSTONE EDGE|WATERSAW|GLEBE MINE", ("SK",)),
    ("Boulby potash", r"\bBOULBY\b|CLEVELAND POTASH", None),
    ("North Yorkshire potash / polyhalite", r"POLYHALITE|YORK POTASH|SIRIUS|WOODSMITH|DOVES NEST|SNEATON|FYLINGDALES", None),
    ("Potash (named)", r"\bPOTASH\b(?! (FARM|COTTAGES?|LANE|ROAD|HALL|HOUSE))", ("SJ", "NZ", "SE", "TA")), ("Anhydrite / gypsum (named)", r"ANHYDRITE|GYPSUM", None),
    ("Salt / brine field (named)", r"SALT BORE|SALT WORKS|BRINE (BORE|WELL|FIELD|SITE)|ROCK SALT", None),
    ("Iron ore (named)", r"IRON ORE|IRONSTONE", None), ("Baryte (named)", r"\bBARYTES?\b", None),
    ("Fluorspar (named)", r"FLUORSPAR|FLUORITE", None), ("Metal mine (named, Cu/Pb/Zn/Sn/W)", r"(COPPER|LEAD|ZINC|TIN|TUNGSTEN|WOLFRAM) MINE", None),
    ("Mineral exploration (named)", r"MINERAL EXPLORATION|MINERAL RECON|\bMRP\b", None),
]
SITES_RE = [(l, re.compile(r), sq) for l, r, sq in SITES]
# site words that are also village / district names: those holes must be >= 30 m (or length not recorded) - site-investigation holes are short
PLACE_NAME_SITES = ("Redmoor", "Halkyn", "Leadhills", "Greenhow", "Weardale", "Wheal", "Foss", "Dolgellau", "Glendinning", "Boulby", "North Yorkshire")
SI_NAME = re.compile(r"\b(ROAD|RD|CIVIC CENTRE|SCHOOL|HOSPITAL|HOUSING|BYPASS|BY-PASS|MOTORWAY|WAREHOUSE|SUPERMARKET|GARAGE|COUNCIL|RDC|UDC|SEWER|SEWAGE|DRAINAGE|QUARRY)\b")
NOT_BOREHOLE = re.compile(r"\bSHAFT\b|MINE PLAN|\(FILE\)|\bADIT\b|\bLEVEL\b|\bPIT\b|\bPITS\b|\bTRIAL PIT\b|\bTP ?\d|\bWELLS? HOUSE|STREET\b")
# not usable as a NEAR anchor (reviewed 20 Dec 2026): plants / smelters / steel or chemical towns, orefield- or region-scale points,
# quarries, and records outside Great Britain (Montserrat, Cayman, Jersey)
NOT_ANCHOR = {487757, 366545, 549355, 359593, 359594, 359595, 366495, 338868, 549336, 528955, 508770, 571370, 508437, 467226, 467380, 446547,
              528950, 508439, 529259, 489150, 446942, 508551, 324972, 324141, 425872, 1233037, 1233011, 1233036, 1233010, 1233009, 367180, 367181,
              1228925, 387345, 309784, 309785, 528752, 1229822,
              447050, 447079, 467221, 467271, 488399, 467971}   # MRDS North Pennine mines stacked on a Durham-city placeholder (54.782,-1.564)
CONSTRUCTION = {"Clay", "Lime", "Crushed Rock", "Sand and Gravel", "Marble", "Miscellaneous Dimension Stones", "Quartz", "Dimension Stone", "Cement", "Limestone"}


def read_dbf():
    f = open(DBF, "rb"); h = f.read(32); n, hl, rl = struct.unpack("<IHH", h[4:12]); fields = []
    while True:
        d = f.read(32)
        if d[0] == 0x0D: break
        fields.append((d[:11].split(b"\0")[0].decode(), d[16]))
    f.seek(hl); idx, p = {}, 1
    for name, ln in fields: idx[name] = (p, p + ln); p += ln
    for _ in range(n):
        r = f.read(rl)
        if r[:1] == b"*": continue
        yield {k: r[a:b].decode("latin-1").strip() for k, (a, b) in idx.items()}


def num(v):
    try: return float(v)
    except (TypeError, ValueError): return None


g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"],
                     password=ENV["LITHODAT_DB_PASSWORD"])
c = g.cursor()

if UNDO:
    c.execute("DELETE FROM drilling.drillholes WHERE created_by = %s", (TAG,)); print("drill holes deleted", c.rowcount)
    c.execute("DELETE FROM core.data_sources WHERE created_by = %s", (TAG,)); print("data sources deleted", c.rowcount)
    g.commit(); print("COMMITTED - rebuild country coverage (build_country_coverage.py)"); sys.exit()

c.execute("SELECT count(*) FROM drilling.drillholes WHERE source_system = %s", (SRC,))
if c.fetchone()[0] and not PREVIEW: sys.exit("already loaded - run --undo first")

# well-located UK metal / industrial-mineral occurrences, in BNG metres
to_bng = Transformer.from_crs(4326, 27700, always_xy=True); to_wgs = Transformer.from_crs(27700, 4326, always_xy=True)
# deposits and mines only: Minerals Yearbook facilities (plants, refineries, smelters) sit in towns and pulled in urban site-investigation holes
c.execute("""SELECT occurrence_id, name, commodities, lon, lat FROM core.occurrences WHERE is_active AND country_name = 'United Kingdom' AND lon IS NOT NULL
             AND coalesce(position_accuracy, '') NOT IN ('TOWN_CENTROID', 'REGIONAL', 'UNRELIABLE', 'AREA_CENTROID')
             AND created_by NOT LIKE 'migration_usgs_myb%%'
             AND name !~* '(facility|plant|refinery|smelter|works|operation|conversion|terminal)'""")
occ, grid = [], collections.defaultdict(list)
for oid, name, cms, lon, lat in c.fetchall():
    if oid in NOT_ANCHOR or (cms and set(cms) <= CONSTRUCTION): continue
    x, y = to_bng.transform(lon, lat); occ.append((oid, name, cms, x, y)); grid[(int(x // 2000), int(y // 2000))].append(len(occ) - 1)
print("well-located UK metal/industrial deposits and mines:", len(occ))


def nearest(x, y, within):
    best = None
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for i in grid.get((int(x // 2000) + dx, int(y // 2000) + dy), ()):
                d = math.hypot(occ[i][3] - x, occ[i][4] - y)
                if d <= within and (best is None or d < best[0]): best = (d, i)
    return best


keep, why = [], collections.Counter(); seen = set()
for r in read_dbf():
    name, sq = r["NAME"].upper(), r["QS"][:2]
    x, y, L = num(r["X"]), num(r["Y"]), num(r["LENGTH"])
    if x is None or y is None or x <= 0: continue
    L = L if L and L > 0 else None
    site = next((l for l, rx, sqs in SITES_RE if rx.search(name) and (sqs is None or sq in sqs)), None)
    if site and (SI_NAME.search(name) or (site.startswith(PLACE_NAME_SITES) and L is not None and L < 30)): site = None
    rules = []
    if site: rules.append("SITE")
    if sq in ("SW", "SX") and L and L >= 100: rules.append("SWSX")
    near2 = nearest(x, y, 2000) if L and L >= 50 else None
    if near2: rules.append("NEAR")
    if not rules: continue
    if NOT_BOREHOLE.search(name): why["dropped: not a borehole (shaft/plan/pit/file/street)"] += 1; continue
    if r["BGS_ID"] in seen: continue
    seen.add(r["BGS_ID"])
    for ru in rules: why[ru] += 1
    near1 = nearest(x, y, 1000)
    keep.append((r, x, y, L, site, "+".join(rules), near1))
print("kept", len(keep), dict(why))

if PREVIEW:
    with open(REVIEW, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["bgs_id", "regno", "name", "grid_ref", "length_m", "year", "confidential", "rules", "site", "linked_occurrence", "link_m"])
        for r, x, y, L, site, rules, n1 in keep:
            w.writerow([r["BGS_ID"], r["REGNO"], r["NAME"], r["GRID_REFER"], L, r["DATE_KNOWN"], r["CONFIDENTI"], rules, site,
                        f"{occ[n1[1]][0]} {occ[n1[1]][1]}" if n1 else "", round(n1[0]) if n1 else ""])
    by = collections.Counter(k[4] or ("Cornwall/Devon >=100 m" if "SWSX" in k[5] else "near occurrence >=50 m") for k in keep)
    for k, v in by.most_common(): print(f"  {v:5}  {k}")
    print("linked within 1 km:", sum(1 for k in keep if k[6]), "| confidential:", sum(1 for k in keep if k[0]["CONFIDENTI"] == "Y"), "| review ->", REVIEW.name)
    sys.exit()

c.execute("SELECT drill_type_id FROM geochem.drill_types WHERE drill_type_code = 'UNKNOWN'"); UNK = c.fetchone()[0]
recs = []
for r, x, y, L, site, rules, n1 in keep:
    lon, lat = to_wgs.transform(x, y)
    yr = int(num(r["DATE_KNOWN"]) or 0)
    elev = num(r["STRTHEIGHT"]); elev = elev if elev else None      # 0.00 = not recorded
    conf = r["CONFIDENTI"] == "Y"
    parts = [f"Source: British Geological Survey, Borehole Index (Single Onshore Borehole Index, snapshot 14 Oct 2026). {CREDIT}",
             f"BGS registration {r['REGNO']}", f"Grid reference {r['GRID_REFER']}", f"Drilled {yr}" if yr > 1800 else None,
             f"Date entered by BGS {r['DATE_ENTER']}" if r["DATE_ENTER"] else None,
             "BGS marks this record confidential: the log is not openly available" if conf else None,
             f"AGS / log link: {r['AGS_LOG_UR']}" if r["AGS_LOG_UR"] else None,
             f"Selected because: {rules}" + (f" ({site})" if site else ""),
             "Index only: purpose, geology and assays are not recorded; length 0 or negative in the index is taken as not recorded"]
    recs.append((SRC, r["BGS_ID"], r["NAME"][:100], site.split(" (")[0][:100] if site else None, "borehole (BGS Borehole Index; type and purpose not recorded)",
                 f"{yr}-01-01" if yr > 1800 else None, L, elev, lat, lon, f"SRID=4326;POINT({lon} {lat})", f"SRID=4326;POINT({lon} {lat})", x, y,
                 "British National Grid (EPSG:27700)", "BGS grid reference", occ[n1[1]][0] if n1 else None,
                 "bgs_nearest_1km" if n1 else None, f"nearest well-located occurrence {round(n1[0])} m: {occ[n1[1]][1]}" if n1 else None,
                 "; ".join(p for p in parts if p)))
execute_values(c, """INSERT INTO drilling.drillholes (source_system, source_hole_id, hole_name, prospect, drill_type_local, date_drilled, total_depth_m,
                     collar_elevation_m, lat, lon, geom, geog, original_x, original_y, original_crs, position_method, occurrence_id, occurrence_link_method,
                     occurrence_link_detail, comments, drill_type_id, is_active, created_by, created_date) VALUES %s""",
               recs, template=f"(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,ST_GeomFromEWKT(%s),ST_GeomFromEWKT(%s)::geography,%s,%s,%s,%s,%s,%s,%s,%s,{UNK},true,'{TAG}',now())",
               page_size=2000)
c.execute("""INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required, attribution_text, is_loaded,
             licence_status, caveats, evidence_location, evidence_date, is_active, created_by, created_date)
             VALUES (%s, 'British Geological Survey (BGS, UKRI)', 'BGS Borehole Index (Single Onshore Borehole Index, SOBI), snapshot 14 Oct 2026',
             'Open Government Licence v3.0', 'https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/', true, %s, true, %s, %s, %s, '2026-12-20', true, %s, now())
             ON CONFLICT DO NOTHING""",
          (SRC, CREDIT, "Cleared: 'BGS Borehole Index readme.txt' in the download zip states the Open Government Licence with this acknowledgement - checked 2026-12-20.",
           "Filtered subset only (mineral-site names, Cornwall/Devon holes >=100 m, holes >=50 m within 2 km of UK metal/industrial occurrences); collars only - "
           "the index has no purpose, geology or assays. Many holes have no recorded length. Confidential records: log not openly available.",
           "D:/CriticalMineralsDB/UK/sobi_borehole_unz/BGS Borehole Index readme.txt", TAG))
c.execute("""SELECT count(*), count(total_depth_m), round(sum(total_depth_m)), count(date_drilled), count(occurrence_id), count(DISTINCT occurrence_id),
             count(*) FILTER (WHERE NOT ST_Equals(geom, geog::geometry)) FROM drilling.drillholes WHERE created_by = %s""", (TAG,))
print("holes, with length, sum m, dated, linked, distinct occ, geom/geog mismatch (must be 0):", c.fetchone())
c.execute("SELECT count(*) FROM drilling.drillholes WHERE created_by = %s AND NOT (lat BETWEEN 49.8 AND 60.9 AND lon BETWEEN -8.7 AND 1.8)", (TAG,))
print("outside GB box (must be 0):", c.fetchone()[0])
if DRY: g.rollback(); print("DRY RUN - rolled back")
else: g.commit(); print("COMMITTED - now rebuild country coverage (build_country_coverage.py)")
