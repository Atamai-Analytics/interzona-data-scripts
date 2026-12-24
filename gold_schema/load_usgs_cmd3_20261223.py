"""USGS Critical mineral deposits of the United States, ver. 3.0 (Sept 2026), 1,271 deposits -> interzona_cm (23 Dec 2026).

Hammarstrom, Woodruff, Dicken and Zach, https://doi.org/10.5066/P9K1HBNT (USGS data release, no use constraints; U.S. public domain).
  core.usgs_critical_deposits            one row per deposit, text as published, linked to core.occurrences
  core.usgs_critical_deposit_resources   resource statements read from the text, one row per commodity grade; ONLY wording of the form
                                         '<tonnage> <unit> @<grade> <commodity>, ...' with every grade understood; everything else stays as text
Existing occurrences are linked, not changed (MRDS id, else same name within 5 km). Deposits with neither become new occurrences.
Figures are as compiled by USGS: many are historical and not compliant with a reporting code, so they are NOT copied to core.resource_estimates.
  python load_usgs_cmd3_20261223.py --dry | (none) | --undo
"""
import collections, csv, time, difflib, os, re, sys, unicodedata, zipfile
import xml.etree.ElementTree as ET
from psycopg2.extras import execute_values, Json
from fix_myb2024_state_20261223 import connect

DRY, UNDO = "--dry" in sys.argv, "--undo" in sys.argv
TAG, SRC = "usgs_cmd3_20261223", "USGS_CRITICAL_DEPOSITS_V3"
XLSX = "D:/CriticalMineralsDB/USA/DATA_GOV/6464de5bd34ec179a83d9e6c.xlsx"
URL = "https://doi.org/10.5066/P9K1HBNT"
CREDIT = "Hammarstrom, J.M., Woodruff, L.G., Dicken, C.L., and Zach, T.A., 2023, Critical mineral deposits of the United States (ver. 3.0, September 2026): U.S. Geological Survey data release, " + URL
RANK = {5: "critical mineral production since 2015 and reported resources", 4: "critical mineral production before 2015 and reported resources", 3: "critical mineral resources, no production reported",
        2: "past producer of other minerals with critical mineral resources", 1: "past critical mineral producer, no reported resources"}
STATUS = {5: "PRODUCER", 4: "PAST_PRODUCER", 3: "PROSPECT", 2: "PAST_PRODUCER", 1: "PAST_PRODUCER"}
# matches rejected on review (deposit name -> always a new occurrence)
HERE = os.path.dirname(os.path.abspath(__file__))
_rv = os.path.join(HERE, "data", "usgs_cmd3_link_review_20261223.csv")
REVIEW = {(r["deposit"], r["state"]): (int(r["occurrence_id"]) if r["occurrence_id"] else None) for r in csv.DictReader(open(_rv, encoding="utf-8"))} if os.path.exists(_rv) else {}

DDL = """
CREATE TABLE core.usgs_critical_deposits (
  cmd_id integer PRIMARY KEY, name text NOT NULL, state text, lat double precision, lon double precision, geom geometry(Point,4326),
  mineral_system text, deposit_type text, critical_minerals text[], deposit_category text, usgs_rank smallint, rank_description text,
  production text, resources text, comments text, source_references text, links text[], mrds_ids text[], ardf_ids text[],
  occurrence_id integer REFERENCES core.occurrences(occurrence_id), link_method text NOT NULL, link_km numeric,
  created_by varchar NOT NULL, created_date timestamptz NOT NULL DEFAULT now());
CREATE INDEX ON core.usgs_critical_deposits (occurrence_id); CREATE INDEX ON core.usgs_critical_deposits USING gin (critical_minerals); CREATE INDEX ON core.usgs_critical_deposits USING gist (geom);
COMMENT ON TABLE core.usgs_critical_deposits IS 'USGS Critical mineral deposits of the United States v3.0 (Sept 2026), 1,271 deposits, text as published. usgs_rank is a category, 5 = recent producer with resources ... 1 = past producer without reported resources; it is not a quality score.';
CREATE TABLE core.usgs_critical_deposit_resources (
  cmd_id integer NOT NULL REFERENCES core.usgs_critical_deposits(cmd_id), statement_no smallint NOT NULL, label text, category text, estimate_year smallint, ore_tonnage numeric, ore_unit text, ore_tonnes numeric,
  commodity text NOT NULL, grade numeric, grade_unit text, statement text NOT NULL, created_by varchar NOT NULL, PRIMARY KEY (cmd_id, statement_no, commodity));
COMMENT ON TABLE core.usgs_critical_deposit_resources IS 'Tonnage and grade read from core.usgs_critical_deposits.resources where the wording is unambiguous. Historical and non-compliant figures included: quote the year and category. ore_tonnes is null when the source says only tons. Statements of one deposit may overlap (reserves inside resources, old and new estimates): never add them up.';
"""


def read():
    N = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"; z = zipfile.ZipFile(XLSX)
    ss = ["".join(t.text or "" for t in si.iter(N + "t")) for si in ET.fromstring(z.read("xl/sharedStrings.xml"))]
    out = []
    for r in ET.fromstring(z.read("xl/worksheets/sheet2.xml")).iter(N + "row"):
        d = {}
        for x in r.iter(N + "c"):
            v = x.find(N + "v")
            if v is not None: d[re.match("[A-Z]+", x.get("r"))[0]] = ss[int(v.text)] if x.get("t") == "s" else v.text
        out.append(d)
    head = out[0]; assert head["A"] == "Deposit_na" and head["U"] == "Links"
    return [{head[k]: str(v).strip() for k, v in r.items() if k in head} for r in out[1:] if r.get("A")]


def join(r, base, n):
    """The release cuts long text into several columns at about 250 characters, always between words."""
    return " ".join(r[f"{base}{i}"] for i in range(1, n + 1) if r.get(f"{base}{i}")).strip() or None


STOP = r"\b(mine|mines|deposit|deposits|project|prospect|property|claims?|district|area|zone|the|occurrence|co|company|no|pit|quarry|and|group|property|of)\b"
def toks(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(STOP, " ", re.sub(r"[^a-z0-9 ]", " ", s)).split()
def same_site(a, b):
    ta, tb = toks(a), toks(b)
    if not ta or not tb: return False
    if ta == tb: return True
    if {t for t in ta if re.search(r"\d", t)} != {t for t in tb if re.search(r"\d", t)}: return False
    if difflib.SequenceMatcher(None, "".join(ta), "".join(tb)).ratio() >= 0.9: return True
    tm = lambda x, y: x == y or (len(x) > 3 and len(y) > 3 and difflib.SequenceMatcher(None, x, y).ratio() >= 0.85)
    la, lb = [x for x in ta if not any(tm(x, y) for y in tb)], [y for y in tb if not any(tm(x, y) for x in ta)]
    return not (len(la) == len(ta) or len(lb) == len(tb) or (la and lb))


NUM = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
UNIT = r"million metric tons|million tonnes|million short tons|million tons|metric tons|metric tonnes|tonnes|short tons|tons|Mst|Mt|kt|mt|st"
TO_T = {"million metric tons": 1e6, "million tonnes": 1e6, "million short tons": 907184.74, "metric tons": 1, "metric tonnes": 1, "tonnes": 1, "short tons": 0.90718474, "Mst": 907184.74, "Mt": 1e6, "kt": 1e3, "mt": 1, "st": 0.90718474}
GRADE = re.compile(rf"^(?:and )?({NUM})\s?(%|g/t|g/mt|g/tonne|ppm|ppb|oz/ton|oz/t|oz/st|opt)\s+((?:e?U3O8|[A-Z][A-Za-z]?(?:[A-Z0-9][A-Za-z0-9]*)*|barite|monazite|graphite|fluorite|zircon|ilmenite|rutile|graphitic carbon))$")
STMT = re.compile(rf"(?P<ton>(?<![\d,.]){NUM})\s?(?P<unit>{UNIT})\b(?: of)?(?: ore)?\s*(?:@|averaging|grading|at an average grade of)\s?(?P<g>.+?)(?=(?:\.\s+[A-Z(])|;|\s\(|\n|\.?\s*$)")
YEAR = re.compile(r"\((?:[A-Za-z .]*?)((?:18|19|20)\d\d)\)")
CLASS = re.compile(r"(?i)\b(measured|indicated|inferred|proven|probable|in[- ]situ|historical|reserves?|resources?)\b")
def parse(text):
    """Tonnage @ grade statements whose every grade is understood. label = the words in front, verbatim; category = the class words in it."""
    rows, no, pos = [], 0, 0; text = text or ""
    for m in STMT.finditer(text):
        lead = text[pos:m.start()]; pos = m.end()
        g_ = re.sub(r"\s+(?:ore|grades?)$", "", m["g"].strip().rstrip("."))
        parts = [p.strip() for p in re.split(r",\s+and\s+|,\s+|\s+and\s+", g_) if p.strip()]
        gr = [GRADE.match(p) for p in parts]
        if not gr or not all(gr): continue
        t = float(m["ton"].replace(",", "")); f = TO_T.get(m["unit"]); ot = t * f if f else None
        if (ot is not None and not 100 <= ot <= 2e10) or any(x[2] == "%" and float(x[1].replace(",", "")) > 100 for x in gr) or len({x[3] for x in gr}) < len(gr): continue   # '609,000 Mt': unit cannot be right
        label = re.split(r"(?<=[a-z\d)%])\.\s+|;\s*", lead)[-1].strip(" .;,:"); ctx = label if CLASS.search(label) else text[:m.start()]
        cat = " + ".join(dict.fromkeys(x.lower().replace("reserves", "reserve").replace("resources", "resource") for x in CLASS.findall(ctx[-160:]))) or None
        y = YEAR.findall(text[:m.start()]); no += 1
        rows += [(no, label[:300] or None, cat, int(y[-1]) if y else None, t, m["unit"], ot, x[3], float(x[1].replace(",", "")), x[2], m[0].strip()) for x in gr]
    return rows


HPQ = "Quartz"
COM = {"aluminum": "Al", "antimony": "Sb", "arsenic": "As", "barite": "Baryte", "beryllium": "Be", "bismuth": "Bi", "boron": "B", "cesium": "Cs", "chromium": "Cr", "cobalt": "Co", "copper": "Cu", "fluorspar": "Fluorite",
       "gallium": "Ga", "germanium": "Ge", "graphite": "Graphite", "hafnium": "Hf", "indium": "In", "lead": "Pb", "lithium": "Li", "magnesium": "Mg", "manganese": "Mn", "nickel": "Ni", "niobium": "Nb", "PGE": "PGE",
       "phosphate": "Phosphate Rock", "potash": "Potash", "REE": "REE", "rhenium": "Re", "rubidium": "Rb", "scandium": "Sc", "silicon": "Si", "silver": "Ag", "tantalum": "Ta", "tellurium": "Te", "tin": "Sn",
       "titanium": "Ti", "tungsten": "W", "uranium": "U", "vanadium": "V", "zinc": "Zn", "zirconium": "Zr", "platinum": "Pt", "palladium": "Pd", "rhodium": "Rh", "iridium": "Ir", "yttrium": "Y", "high purity quartz": HPQ}

def minerals(s):
    """Published list, with the two missing commas ('tantalum tin', 'palladium rhenium') and 'fluorite' put right."""
    s = s.replace("tantalum tin", "tantalum, tin").replace("palladium rhenium", "palladium, rhenium").replace("High purity", "high purity")
    return list(dict.fromkeys("fluorspar" if m.strip() == "fluorite" else m.strip() for m in s.split(",") if m.strip()))


def undo(c):
    c.execute("DROP TABLE IF EXISTS core.usgs_critical_deposit_resources; DROP TABLE IF EXISTS core.usgs_critical_deposits")
    c.execute("DELETE FROM core.external_ids WHERE created_by = %s", (TAG,)); print("external ids", c.rowcount)
    c.execute("DELETE FROM core.occurrence_commodities WHERE created_by = %s", (TAG,)); print("commodities", c.rowcount)
    for t in ("core.occurrence_geology_map", "core.occurrence_water_risk", "core.occurrence_footprints"):
        c.execute(f"DELETE FROM {t} x USING core.occurrences o WHERE o.occurrence_id = x.occurrence_id AND o.created_by = %s", (TAG,))
    c.execute("DELETE FROM core.conflict_proximity p USING core.occurrences o WHERE p.site_type = 'occurrence' AND p.site_id = o.occurrence_id AND o.created_by = %s", (TAG,))
    c.execute("DELETE FROM core.occurrences WHERE created_by = %s", (TAG,)); print("occurrences", c.rowcount)
    c.execute("DELETE FROM core.data_sources WHERE source_system = %s", (SRC,))


def load(c):
    c.execute("SELECT to_regclass('core.usgs_critical_deposits')")
    if c.fetchone()[0]: sys.exit("already loaded - run --undo first")
    R = read(); assert len(R) == 1271, len(R); c.execute(DDL)
    c.execute("SELECT commodity_name, commodity_id FROM core.commodities WHERE is_active"); cid = dict(c.fetchall())
    unknown = {m for r in R for m in minerals(r["CritMin"]) if COM.get(m) not in cid}; assert not unknown, unknown
    c.execute("SELECT jurisdiction_id FROM core.jurisdictions WHERE level = 'COUNTRY' AND iso_code3 = 'USA'"); usa = c.fetchone()[0]
    mr = [(i, m) for i, r in enumerate(R) for m in re.findall(r"dep_id=(\d+)", r.get("Links", ""))]
    c.execute("""SELECT e.source_id, o.occurrence_id, o.name, o.lat, o.lon FROM core.external_ids e JOIN core.occurrences o ON o.occurrence_id = e.entity_id
                 WHERE e.source_system = 'USGS_MRDS' AND e.entity_type = 'OCCURRENCE' AND o.is_active AND e.source_id = ANY(%s)""", ([m for _, m in mr],)); M = {x[0]: x[1:] for x in c.fetchall()}
    c.execute("CREATE TEMP TABLE d (i int, g geography)"); execute_values(c, "INSERT INTO d VALUES %s", [(i, float(r["Long_WGS84"]), float(r["Lat_WGS84"])) for i, r in enumerate(R)], template="(%s, ST_MakePoint(%s,%s)::geography)", page_size=2000); c.execute("ANALYZE d")
    c.execute("""SELECT d.i, o.occurrence_id, o.name, ST_Distance(o.geog, d.g)/1000 FROM d CROSS JOIN LATERAL (SELECT * FROM core.occurrences o WHERE ST_DWithin(o.geog, d.g, 5000)) o WHERE o.is_active AND coalesce(o.position_accuracy,'') NOT IN ('REGIONAL','UNRELIABLE','COUNTY_CENTROID') ORDER BY 1, 4""")
    print(time.strftime("%H:%M:%S"), "near", flush=True)
    near = collections.defaultdict(list)
    for i, *x in c.fetchall(): near[i].append(x)
    print(time.strftime("%H:%M:%S"), "cnt,", flush=True)
    cnt, new, far, nm_log, res, out, ext, occ_com = collections.Counter(), [], [], [], [], [], [], []
    from math import radians, sin, cos, asin, sqrt
    km = lambda a, b, p, q: 12742 * asin(sqrt(sin(radians(p - a) / 2) ** 2 + cos(radians(a)) * cos(radians(p)) * sin(radians(q - b) / 2) ** 2))
    for i, r in enumerate(R):
        la, lo, rank = float(r["Lat_WGS84"]), float(r["Long_WGS84"]), int(r["Rank"]); name = r["Deposit_na"]
        ids = re.findall(r"dep_id=(\d+)", r.get("Links", "")); occ = method = dist = None
        if (name, r["State"]) in REVIEW: occ = REVIEW[(name, r["State"])]; method = "reviewed" if occ else None
        else:
            h = sorted((km(la, lo, M[m][2], M[m][3]), M[m]) for m in ids if m in M and M[m][2] is not None)
            if h and h[0][0] <= 25: dist, x = h[0]; occ, method = x[0], "mrds_id"
            elif h: far.append((name, r["State"], round(h[0][0]), h[0][1][1]))
            if not occ:
                names = [name] + re.findall(r"\(([^)]+)\)", name) + [re.sub(r"\([^)]*\)", "", name)] + name.split("/")
                x = next((x for x in near[i] if any(same_site(n, x[1]) for n in names if len(n) > 2)), None)
                if x: occ, method, dist = x[0], "name_nearby", x[2]; nm_log.append((name, r["State"], "->", x[1], round(x[2], 1)))
        crit = minerals(r["CritMin"])
        prod, rsc, com = join(r, "Prduction", 3), join(r, "Resources", 4), join(r, "Comments", 3)
        if not occ:
            method = "new_occurrence"
            note = " | ".join(x for x in [f"{name} ({r['State']}): USGS Critical mineral deposits of the United States v3.0 (2026), {URL}", f"USGS category: {RANK[rank]}", f"Mineral system: {r.get('MinSystem')}; deposit type: {r.get('DepType')}",
                                          f"Production: {prod}" if prod else "", f"Resources: {rsc}" if rsc else "", f"Load tag {TAG}"] if x)
            c.execute("""INSERT INTO core.occurrences (name, is_deposit, jurisdiction_id, geom, status, mineralization_style, comments, is_active, created_by, created_date)
                         VALUES (%s, true, %s, ST_SetSRID(ST_MakePoint(%s,%s),4326), %s, %s, %s, true, %s, now()) RETURNING occurrence_id""", (name, usa, lo, la, STATUS[rank], (r.get("DepType") or "")[:250] or None, note, TAG)); occ = c.fetchone()[0]
            occ_com += [(occ, cid[COM[m]], "PRIMARY" if k == 0 else "SECONDARY", True, TAG) for k, m in enumerate(crit)]
            new.append((occ, name, r["State"], r["CritMin"], [(x[1], round(x[2], 1)) for x in near[i][:4]]))
        cnt[method] += 1
        links = [x for x in re.split(r"[;\s]+", r.get("Links", "")) if x.startswith("http")]
        out.append((i + 1, name, r["State"], la, lo, lo, la, r.get("MinSystem"), r.get("DepType"), crit, r["DepCat"], rank, RANK[rank], prod, rsc, com, r.get("References"), links, ids, re.findall(r"ardf_num=(\w+)", r.get("Links", "")), occ, method, round(dist, 3) if dist is not None else None, TAG))
        res += [(i + 1, *x, TAG) for x in parse(rsc)]
        ext.append(("OCCURRENCE", occ, SRC, f"{r['State']}|{name}|{i + 1}"[:250], {"mrds_id": "EXACT", "name_nearby": "MEDIUM", "reviewed": "MEDIUM", "new_occurrence": "SOURCE"}[method], TAG))
    execute_values(c, "INSERT INTO core.external_ids (entity_type, entity_id, source_system, source_id, match_confidence, created_by) VALUES %s ON CONFLICT DO NOTHING", ext, page_size=2000)
    execute_values(c, "INSERT INTO core.occurrence_commodities (occurrence_id, commodity_id, commodity_role, is_active, created_by) VALUES %s", occ_com, page_size=1000)
    execute_values(c, """INSERT INTO core.usgs_critical_deposits (cmd_id,name,state,lat,lon,geom,mineral_system,deposit_type,critical_minerals,deposit_category,usgs_rank,rank_description,production,resources,comments,source_references,links,mrds_ids,ardf_ids,occurrence_id,link_method,link_km,created_by) VALUES %s""",
                   out, template="(%s,%s,%s,%s,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326),%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", page_size=500)
    execute_values(c, "INSERT INTO core.usgs_critical_deposit_resources (cmd_id,statement_no,label,category,estimate_year,ore_tonnage,ore_unit,ore_tonnes,commodity,grade,grade_unit,statement,created_by) VALUES %s", res, page_size=500)
    print(time.strftime("%H:%M:%S"), "n = ", flush=True)
    n = [x[0] for x in new]
    c.execute("""INSERT INTO core.occurrence_geology_map (occurrence_id, unit_id, polygon_id) SELECT DISTINCT ON (o.occurrence_id) o.occurrence_id, p.unit_id, p.polygon_id FROM core.occurrences o JOIN core.geology_map_polygons p ON ST_Intersects(p.geom, o.geom) WHERE o.occurrence_id = ANY(%s) ORDER BY o.occurrence_id, ST_Area(p.geom)""", (n,)); print("geology", c.rowcount)
    c.execute("""INSERT INTO core.occurrence_water_risk (occurrence_id, string_id, pfaf_id) SELECT DISTINCT ON (o.occurrence_id) o.occurrence_id, u.string_id, u.pfaf_id FROM core.occurrences o JOIN core.water_risk_units u ON ST_Intersects(u.geom, o.geom) WHERE o.occurrence_id = ANY(%s) ORDER BY o.occurrence_id, u.area_km2""", (n,)); print("water", c.rowcount)
    c.execute("""INSERT INTO core.occurrence_footprints (occurrence_id, footprint_id, distance_m) SELECT o.occurrence_id, f.footprint_id, round(ST_Distance(o.geog, f.geom::geography)::numeric, 0) FROM core.occurrences o JOIN core.mine_footprints f ON ST_DWithin(f.geom::geography, o.geog, 1000) WHERE o.occurrence_id = ANY(%s)""", (n,)); print("footprints", c.rowcount)
    c.execute("""INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required, attribution_text, is_loaded, licence_status, caveats, evidence_location, evidence_date)
                 VALUES (%s, 'U.S. Geological Survey', 'Critical mineral deposits of the United States v3.0 (Sept 2026) - 1,271 deposits', 'U.S. public domain (USGS data release; metadata: no access or use constraints)', 'https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits', false, %s, true, 'OK', %s, %s, '2026-12-23')""",
              (SRC, CREDIT, "Resource figures are as compiled by USGS, many historical and not compliant with a reporting code.", "https://www.sciencebase.gov/catalog/item/6464de5bd34ec179a83d9e6c (metadata xml: accconst/useconst None)"))
    c.execute("GRANT SELECT ON core.usgs_critical_deposits, core.usgs_critical_deposit_resources TO cm_app_readonly")
    dup = collections.Counter(x[20] for x in out); print("links", dict(cnt), "| occurrences shared by several deposits", sum(v > 1 for v in dup.values()))
    print("parsed", len({x[0] for x in res}), "deposits,", len({x[:2] for x in res}), "statements,", len(res), "grade rows; with resource text", sum(bool(x[14]) and not re.match("(?i)(unknown|none)", x[14]) for x in out))
    for t, L in (("MRDS point > 25 km away, id not used", far), ("NAME MATCHES", nm_log), ("NEW", new)):
        print("##", t, len(L)); [print("  ", x) for x in L]


if __name__ == "__main__":
    g, c = connect(); c.execute("SET statement_timeout = 0")
    (undo if UNDO else load)(c)
    if DRY: g.rollback(); print("DRY - rolled back")
    else: g.commit(); print("COMMITTED")
