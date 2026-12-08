"""Ontario Mineral Inventory (OMI) -> interzona_cm (core.occurrences, occurrence_commodities, external_ids, resource_estimates). Tag ontario_omi_<date>.

LICENCE: King's Printer for Ontario licence C/N 0275/26/A to Interzona.ai LLC (evidence D:/CriticalMineralsDB/Documents/Licence_Evidence/CANADA_ONTARIO_OMI/).
The licence runs "from the last date of execution by the parties" (s. 4.1), so a real load needs Ontario's countersignature first:
    python load_ontario_omi.py --dry                          trial run, everything rolled back (allowed before countersignature)
    python load_ontario_omi.py --countersigned 2026-12-15     real load; give the date Ontario countersigned
    python load_ontario_omi.py --undo                         remove everything this load added (attached comments restored from the backup CSV)
Display duties (s. 2.1-2.3): citation + "(c) King's Printer for Ontario, <year>. Reproduced with permission." on the same page as the data -> app
src/lib/ontario.ts. No Ontario logos (s. 2.4).

Source: OMI_db.zip (OMI.accdb, December 2, 2026 update), downloaded 7 Dec 2026 from
https://www.geologyontario.mines.gov.on.ca/mmd/mines/ogs/databases/ to D:/CriticalMineralsDB/Canada/Ontario_OMI_20261207 (extracted/db/OMI.accdb).
Rules
  * Records whose commodities are only building stone, structural materials (crushed stone, clay, gravel, shale ...), fuels (peat, lignite, oil shale),
    aggregate or specimens are NOT loaded (same rule as the NGU / GSI / MIN4EU loads); kimberlite alone is not a commodity, so kimberlite-only
    records are left out too (counted in the log).
  * status: Producing Mine / Producing Quarry -> PRODUCER; Past Producing Mine (+ Low Tonnage) / Past Producing Quarry -> PAST_PRODUCER;
    Deposit -> UNKNOWN with is_deposit (OMI 'Deposit' = resource outlined by drilling, not mined); Prospect -> PROSPECT;
    Occurrence / Discretionary Occurrence -> OCCURRENCE. is_deposit also for Producing / Past Producing Mine (OMI tonnage minimum met).
  * name: OMI ranking-1 name; other names in comments. Commodities: OMI ranking order, first PRIMARY, rest SECONDARY.
  * deposit type: OMI classifications (ranking order) in mineralization_style.
  * coordinates: OMI LAT_DEC / LNG_DEC (NAD83, treated as WGS84 - under 2 m apart in Ontario).
  * duplicates (Yukon rule): an active occurrence within 200 m, or within 1 km sharing a name word. Old USGS MRDS records are MERGED into the
    OMI occurrence (references re-pointed, MRDS row made inactive; OMI status wins - it is current, MRDS is not); a match to any other source
    (ICMM, MYB, IAEA, porphyry ...) attaches the OMI id and facts to that occurrence (no new row, its status kept). Every action is logged to CSV.
  * resources: one resource_estimates row per OMI resource statement x commodity with a numeric grade. Categories: CIM terms kept
    (Measured / Indicated / Inferred / Proven / Probable and combinations); 'Possible', 'Recoverable' -> historic; 'Unclassified' ->
    'Resource, category not stated'; 'Assay' and 'Exhausted' are not resources and are skipped. Reporting standard: CIM categories from 2001 on ->
    'NI 43-101 (OGS compilation)', everything else 'Historic estimate'. oz/ton (short) -> g/t (x 34.2857). Tonnage = OMI TONNES (t).
  * production: OMI production records are summarised in comments (latest 6, with source) - not summed, as OMI mixes annual and cumulative records.
"""
import collections, csv, datetime, difflib, os, re, sys, unicodedata
import numpy as np
import psycopg2, pyodbc
from psycopg2.extras import execute_values
from scipy.spatial import cKDTree

DRY, UNDO = "--dry" in sys.argv, "--undo" in sys.argv
CSIGN = sys.argv[sys.argv.index("--countersigned") + 1] if "--countersigned" in sys.argv else None
if not (DRY or UNDO):
    assert CSIGN and re.fullmatch(r"20\d\d-\d\d-\d\d", CSIGN), "real load needs --countersigned YYYY-MM-DD (Ontario's countersignature date); use --dry before that"
TAG = "ontario_omi_20261207"
SRC, RSRC = "ONTARIO_OMI", "ONTARIO_OMI_RESOURCES"
ACCDB = "D:/CriticalMineralsDB/Canada/Ontario_OMI_20261207/extracted/db/OMI.accdb"
UPDATE, ACCESSED, YEAR = "December 2026", "December 7, 2026", 2026
CITATION = (f"Ontario Geological Survey {YEAR}. Ontario Mineral Inventory; Ontario Geological Survey, online database, {UPDATE}, "
            f"www.hub.geologyontario.mines.gov.on.ca. [accessed {ACCESSED}]")
LEGEND = f"© King's Printer for Ontario, {YEAR}. Reproduced with permission."
CREDIT = f"Source: {CITATION}. {LEGEND}"
HERE = os.path.dirname(os.path.abspath(__file__))
STAMP = f"{datetime.datetime.now():%Y%m%d_%H%M%S}"
BACKUP = os.path.join(HERE, "ontario_omi_attach_backup.csv")
MRDS_TAG = "migration_mrds_20261014"
ENV = {}
for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
    l = l.strip()
    if l and not l.startswith("#") and "=" in l:
        k, v = l.split("=", 1); ENV[k.strip()] = v.strip().strip('"').strip("'")


def log(*a):
    print(datetime.datetime.now().strftime("%H:%M:%S"), *a, flush=True)


g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"],
                     password=ENV["LITHODAT_DB_PASSWORD"], keepalives=1, keepalives_idle=60, keepalives_interval=15, keepalives_count=4)
c = g.cursor(); c.execute("SET statement_timeout = 0")

# tables whose occurrence_id is repointed when an MRDS record merges into an OMI record: (table, primary-key column)
REPOINT = [("core.projects", "project_id"), ("core.resource_estimates", "resource_estimate_id"), ("docs.documents", "document_id"),
           ("geochem.samples", "sample_id"), ("core.occurrence_ownership", "ownership_id"), ("geochem.occurrence_mineralogy", "occurrence_mineralogy_id"),
           ("geochem.occurrence_endowment", "occurrence_endowment_id"), ("docs.document_chunks", "chunk_id")]
MERGE_BACKUP = os.path.join(HERE, "ontario_omi_merge_backup.json")   # every row changed or dropped by the MRDS merges, for --undo

if UNDO:
    import json
    c.execute("DELETE FROM core.resource_estimates WHERE created_by = %s", (TAG,)); log("resource rows deleted", c.rowcount)
    if os.path.exists(MERGE_BACKUP):
        mb = json.load(open(MERGE_BACKUP, encoding="utf-8"))
        # sample links: remove what the merge put on the OMI records, put the MRDS links back as they were
        for new, sids in mb["links_added"].items():
            c.execute("DELETE FROM geochem.sample_occurrence_links WHERE occurrence_id = %s AND sample_id = ANY(%s)", (int(new), sids))
        execute_values(c, "INSERT INTO geochem.sample_occurrence_links (sample_id, occurrence_id, distance_m, is_nearest) VALUES %s ON CONFLICT DO NOTHING",
                       [tuple(x) for x in mb["links_removed"]], page_size=5000)
        log("sample links restored", len(mb["links_removed"]))
        for tbl, pk, pkv, old in mb["repointed"]:
            if tbl == "core.external_ids":
                c.execute("UPDATE core.external_ids SET entity_id = %s WHERE external_id_id = %s", (old, pkv))
            else:
                c.execute(f"UPDATE {tbl} SET occurrence_id = %s WHERE {pk} = %s", (old, pkv))
        for tbl, row in mb["dropped"]:
            c.execute(f"INSERT INTO {tbl} SELECT * FROM json_populate_record(null::{tbl}, %s::json)", (json.dumps(row),))
        c.execute("UPDATE core.occurrences SET is_active = true, modified_by = %s, modified_date = now() WHERE occurrence_id = ANY(%s)",
                  (TAG + "_undo", mb["deactivated"]))
        log("MRDS rows reactivated", c.rowcount, "| references restored", len(mb["repointed"]), "| duplicate rows re-inserted", len(mb["dropped"]))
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

# OMI commodity code -> core.commodities name. Codes not listed (building stone ST*, structural CS* / CLAY / MARB / GRAV / SHAL ..., fuels, aggregate,
# specimens, kimberlite, chert, calcium) do not qualify a record and are only named in comments.
CMAP = {
    "AU": "Au", "CU": "Cu", "AG": "Ag", "ZN": "Zn", "NI": "Ni", "PB": "Pb", "U": "U", "FE": "Fe", "MO": "Mo", "CO": "Co", "TH": "Th", "PT": "Pt",
    "PD": "Pd", "MAGN": "Magnetite", "NB": "Nb", "LI": "Li", "TA": "Ta", "TI": "Ti", "AS": "As", "W": "W", "RB": "Rb", "CR": "Cr", "CS": "Cs",
    "BE": "Be", "BI": "Bi", "V": "V", "SB": "Sb", "SN": "Sn", "ZR": "Zr", "MN": "Mn", "Y": "Y", "TE": "Te", "SE": "Se", "LA": "La", "ND": "Nd",
    "RH": "Rh", "IR": "Ir", "GA": "Ga", "RU": "Ru", "CD": "Cd", "HG": "Hg", "IN": "In", "CE": "Ce", "GD": "Gd", "YB": "Yb", "SC": "Sc", "MGNS": "Mg",
    "AL": "Al", "LU": "Lu", "PR": "Pr", "TB": "Tb", "DY": "Dy", "SM": "Sm", "ER": "Er", "EU": "Eu", "TM": "Tm", "HO": "Ho", "GE": "Ge", "HF": "Hf",
    "MG": "Mg", "REE": "REE", "SR": "Sr", "BARM": "Ba", "ACTI": "Tremolite Actinolite", "TREM": "Tremolite Actinolite",
    "SULP": "Pyrite", "MICA": "Mica", "FELD": "Feldspar", "GRAP": "Graphite", "SS": "Silica Sand", "SSTN": "Silica Sand", "SALT": "Salt",
    "LIME": "Limestone", "BARI": "Baryte", "PHOS": "Phosphate Rock", "FLUO": "Fluorite", "ASBE": "Asbestos", "DIAM": "Diamond", "TALC": "Talc",
    "SOAP": "Talc", "GARN": "Garnet", "CORU": "Corundum", "NEPH": "Nepheline Syenite", "TOUR": "Tourmaline", "CALC": "Calcite", "MRBL": "Marble",
    "GYPS": "Gypsum", "SILL": "Sillimanite", "WOLL": "Wollastonite", "DIAT": "Diatomite", "KYAN": "Kyanite", "MGM": "Mg", "VERM": "Vermiculite",
    "QTZ": "Quartz", "SILI": "SiO2", "OCHR": "Ochre", "SERP": "Serpentine", "APAT": "Apatite", "HEM": "Hematite", "BENT": "Bentonite", "AGAT": "Agate",
    "GMAM": "Amethyst", "GMAP": "Apatite Gemstone", "GMHM": "Hematite Gemstone", "GMFD": "Feldspar Gemstone", "GMBE": "Beryl", "GMSD": "Sodalite",
    "GMZR": "Zircon Gemstone", "GMCR": "Corundum Gemstone", "GMGT": "Garnet Gemstone",
}
STATUS = {"Producing Mine": ("PRODUCER", True), "Producing Quarry": ("PRODUCER", False), "Past Producing Mine": ("PAST_PRODUCER", True),
          "Past Producing Mine (Low Tonnage)": ("PAST_PRODUCER", False), "Past Producing Quarry": ("PAST_PRODUCER", False),
          "Deposit": ("UNKNOWN", True), "Prospect": ("PROSPECT", False), "Occurrence": ("OCCURRENCE", False),
          "Discretionary Occurrence": ("OCCURRENCE", False)}
CIM = {"Indicated Mineral Resource": "Indicated", "Inferred Mineral Resource": "Inferred", "Measured Mineral Resource": "Measured",
       "Measured + Indicated Mineral Resource": "Measured+Indicated", "Probable Mineral Reserve": "Probable", "Proven Mineral Reserve": "Proven",
       "Proven + Probable Mineral Reserve": "Proven+Probable"}
OLDCAT = {"Possible": "Possible (historic)", "Recoverable": "Recoverable (historic)", "Unclassified": "Resource, category not stated"}
GENERIC = {"mine", "mines", "lake", "deposit", "showing", "showings", "property", "prospect", "occurrence", "zone", "river", "creek", "mount",
           "north", "south", "east", "west", "gold", "copper", "silver", "nickel", "the", "and", "site", "claim", "claims", "group", "main", "number",
           "project", "district", "hill", "mountain", "range", "central", "upper", "lower", "township", "quarry", "island", "point",
           # town / district names that many unrelated records share
           "timmins", "sudbury", "cobalt", "porcupine", "kenora", "thunder", "marathon", "wawa", "elliot", "bancroft", "madoc", "kirkland",
           "larder", "beardmore", "geraldton", "matachewan", "gowganda", "schreiber", "hemlo", "sault", "ontario", "canada"}


def plain(name):
    return unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()   # "Côté" -> "cote"


def words(name):
    t = re.sub(r"[^a-z0-9 ]", " ", plain(name))
    return {w for w in t.split() if len(w) >= 4 and w not in GENERIC and not w.isdigit()}


def num(s):
    try:
        return float(str(s).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def fmt(x):
    return f"{x:,.0f}" if x >= 100 else f"{x:,.3g}"


# ---------------------------------------------------------------- read OMI
a = pyodbc.connect(r"DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};DBQ=" + ACCDB, readonly=True).cursor()
rows = lambda sql: a.execute(sql).fetchall()
md = rows("""SELECT d.ID, d.MDI_IDENT, d.LAT_DEC, d.LNG_DEC, s.DEPOSIT_STATUS, d.LOCATION_METHOD, d.UPDATED_AT FROM MINERAL_DEPOSIT d
             INNER JOIN DEPOSIT_STATUS_LOV s ON d.DEPOSIT_STATUS_ID = s.ID""")
names = collections.defaultdict(list)
for r in rows("SELECT MD_ID, MD_NAME, RANKING FROM DEPOSIT_NAME ORDER BY MD_ID, RANKING"):
    if r.MD_NAME and r.MD_NAME.strip() and r.MD_NAME.strip() not in names[r.MD_ID]: names[r.MD_ID].append(r.MD_NAME.strip())
cdesc = {r.ID.strip(): r.DESCRIPTION for r in rows("SELECT ID, DESCRIPTION FROM COMMODITY")}
coms = collections.defaultdict(list)
for r in rows("SELECT MD_ID, COMMODITY_CODE, RANKING, QUALIFIER FROM COMMODITY_OCCURRENCE ORDER BY MD_ID, RANKING"):
    coms[r.MD_ID].append(r.COMMODITY_CODE.strip())
klass = collections.defaultdict(list)
for r in rows("""SELECT c.MD_ID, l.DEPOSIT_CLASSIFICATION FROM CLASSIFICATION c INNER JOIN DEPOSIT_CLASSIF_LOV l ON c.DEPOSIT_CLASSIF_ID = l.ID
                 ORDER BY c.MD_ID, c.CLASSIFICATION_RANKING"""):
    if r.DEPOSIT_CLASSIFICATION not in klass[r.MD_ID]: klass[r.MD_ID].append(r.DEPOSIT_CLASSIFICATION)
town = {}
for r in rows("""SELECT ta.MD_ID, t.NAME, ta.RANKING FROM TOWNSHIP_AREA ta INNER JOIN TOWNSHIP t ON ta.TOWNSHIP_ID = t.ID ORDER BY ta.MD_ID, ta.RANKING"""):
    town.setdefault(r.MD_ID, r.NAME)
prod = collections.defaultdict(list)
pc = collections.defaultdict(list)
for r in rows("SELECT PRODUCTION_ID, COMMODITY_CODE, COMMODITY_MASS, UNIT_OF_MEASURE FROM PRODUCTION_COMMODITY"):
    if r.COMMODITY_MASS is not None: pc[r.PRODUCTION_ID].append(f"{cdesc.get((r.COMMODITY_CODE or '').strip(), r.COMMODITY_CODE)} {fmt(float(r.COMMODITY_MASS))} {(r.UNIT_OF_MEASURE or '').lower()}".strip())
for r in rows("SELECT ID, MD_ID, YEAR_FROM, YEAR_TO, TONNES, SOURCE FROM PRODUCTION"):
    prod[r.MD_ID].append(r)

stats = collections.Counter()
recs = []
for d in md:
    codes = coms.get(d.ID, [])
    mapped = []
    for cd in codes:
        if cd in CMAP and CMAP[cd] not in mapped: mapped.append(CMAP[cd])
    if not mapped:
        stats["not loaded: " + ("kimberlite only" if codes and set(codes) <= {"KIMB"} else "no qualifying commodity (stone / structural / fuel / specimen)")] += 1
        continue
    st, dep = STATUS[d.DEPOSIT_STATUS]
    nm = names.get(d.ID) or [d.MDI_IDENT]
    ps = sorted(prod.get(d.ID, []), key=lambda p: (p.YEAR_TO or p.YEAR_FROM or 0), reverse=True)
    ptxt = []
    for p in ps[:6]:
        yrs = f"{p.YEAR_FROM}" + (f"-{p.YEAR_TO}" if p.YEAR_TO and p.YEAR_TO != p.YEAR_FROM else "") if p.YEAR_FROM else (str(p.YEAR_TO) if p.YEAR_TO else "year not stated")
        ptxt.append(f"{yrs}: {fmt(float(p.TONNES))} t" + (f" ({', '.join(pc[p.ID])})" if pc.get(p.ID) else "") + (f" [{p.SOURCE.strip()}]" if p.SOURCE else ""))
    upd = d.UPDATED_AT.strftime("%Y-%m-%d") if hasattr(d.UPDATED_AT, "strftime") else str(d.UPDATED_AT or "")[:11]
    note = "; ".join(x for x in [
        f"Ontario Mineral Inventory {d.MDI_IDENT}: {nm[0]}", f"OMI status: {d.DEPOSIT_STATUS}",
        f"also known as: {', '.join(nm[1:6])}" if len(nm) > 1 else "",
        f"commodities (OMI order): {', '.join(cdesc.get(cd, cd) for cd in codes)}",
        f"deposit type: {', '.join(klass[d.ID][:4])}" if klass.get(d.ID) else "",
        f"township/area: {town[d.ID]}" if d.ID in town else "", f"location method: {d.LOCATION_METHOD}" if d.LOCATION_METHOD else "",
        (f"OMI production records ({len(ps)}; latest shown, not summed): " + " | ".join(ptxt)) if ptxt else "",
        f"record updated {upd}" if upd else ""] if x)
    recs.append(dict(md=d.ID, sid=d.MDI_IDENT, name=nm[0], lat=float(d.LAT_DEC), lon=float(d.LNG_DEC), status=st, is_deposit=dep,
                     style=", ".join(klass.get(d.ID, [])[:4]) or None, cnames=mapped, comments=f"{note} | {CREDIT}"))
    stats["load: " + d.DEPOSIT_STATUS] += 1
log("OMI records", len(md), "| to load", len(recs))
for k, v in sorted(stats.items()): log("  ", k, v)
for r in recs:
    assert 41.6 < r["lat"] < 57 and -95.3 < r["lon"] < -74.3, (r["sid"], r["lat"], r["lon"])

c.execute("SELECT count(*) FROM core.external_ids WHERE source_system = %s", (SRC,)); assert c.fetchone()[0] == 0, "OMI already loaded"
c.execute("SELECT jurisdiction_id FROM core.jurisdictions WHERE level = 'STATE_PROVINCE' AND name = 'Ontario'"); ONT = c.fetchone()[0]
c.execute("SELECT lower(commodity_name), commodity_id FROM core.commodities"); COM = dict(c.fetchall())
for v in CMAP.values(): assert v.lower() in COM, v

# ---------------------------------------------------------------- duplicates against existing active occurrences in/near Ontario
c.execute("""SELECT occurrence_id, name, lat, lon, created_by, comments FROM core.occurrences
             WHERE is_active AND lat BETWEEN 41.4 AND 57.2 AND lon BETWEEN -95.5 AND -74.0 AND lat IS NOT NULL""")
ex = c.fetchall()
lat0 = np.radians(48)
xy = lambda la, lo: np.column_stack([np.radians(np.asarray(lo, float)) * np.cos(lat0) * 6371000, np.radians(np.asarray(la, float)) * 6371000])
tree = cKDTree(xy([e[2] for e in ex], [e[3] for e in ex]))
P = xy([r["lat"] for r in recs], [r["lon"] for r in recs])
def squash(name):
    t = re.sub(r"[^a-z0-9 ]", " ", plain(name))
    return "".join(w for w in t.split() if w not in GENERIC)


def same_name(a, b):
    if words(a) & words(b): return True
    sa, sb = squash(a), squash(b)   # "Mc Creedy West" = "McCreedy West Mine"
    return len(sa) >= 5 and len(sb) >= 5 and (sa == sb or difflib.SequenceMatcher(None, sa, sb).ratio() >= 0.85)


FACILITY = re.compile(r"refiner|smelter|\bplant\b|processing|facility|materials park|\bmill\b|concentrator|tailings", re.I)
cand = []
for i, r in enumerate(recs):
    for j in tree.query_ball_point(P[i], 1000):
        dd = float(np.hypot(*(P[i] - tree.data[j])))
        nm = same_name(r["name"], ex[j][1])
        if nm or (dd <= 200 and not FACILITY.search(ex[j][1] or "")):   # a plant / refinery near an old mine is not the same thing
            cand.append((0 if nm else 1, dd, i, j))
cand.sort()   # name-matching pairs first, then nearest
# pass 1: other sources (ICMM, MYB, IAEA ...) - one OMI record per existing occurrence and vice versa; the OMI facts attach to it
# pass 2: old USGS MRDS records - one OMI record may absorb several (MRDS often lists a mine two or three times); not for OMI records attached in pass 1
merge, attach, usedi, usedj = [], [], set(), set()
for _, dd, i, j in cand:
    if ex[j][4] == MRDS_TAG or i in usedi or j in usedj: continue
    usedi.add(i); usedj.add(j)
    attach.append((i, ex[j][0], round(dd), ex[j][1], ex[j][5]))
for _, dd, i, j in cand:
    if ex[j][4] != MRDS_TAG or i in usedi or j in usedj: continue
    usedj.add(j)
    merge.append((i, ex[j][0], round(dd), ex[j][1], ex[j][5]))
log("existing occurrences in the Ontario box", len(ex), "| MRDS to merge", len(merge), "| other matches (attach)", len(attach))
attach_idx = {x[0] for x in attach}
# review: existing Canadian occurrences in the box left unmatched, with the nearest OMI record (to tune the match rule)
otree = cKDTree(P)
rev = []
for j, e in enumerate(ex):
    if j in usedj: continue
    dd, i = otree.query(xy([e[2]], [e[3]])[0])
    if dd <= 5000: rev.append((e[0], e[1], e[4], round(float(dd)), recs[i]["sid"], recs[i]["name"], recs[i]["status"]))
with open(os.path.join(HERE, f"ontario_omi_unmatched_review_{STAMP}{'_DRY' if DRY else ''}.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["occurrence_id", "name", "created_by", "nearest_omi_m", "omi_id", "omi_name", "omi_status"]); w.writerows(rev)
log("unmatched existing occurrences with an OMI record within 5 km", len(rev))

ins, keep = [], []
for i, r in enumerate(recs):
    if i in attach_idx: continue
    keep.append(i)
    ins.append((r["name"][:250], r["is_deposit"], ONT, f"SRID=4326;POINT({r['lon']} {r['lat']})", r["status"], r["style"], r["comments"], True, TAG))
ids = execute_values(c, """INSERT INTO core.occurrences (name, is_deposit, jurisdiction_id, geom, status, mineralization_style, comments, is_active, created_by,
                           created_date) VALUES %s RETURNING occurrence_id""",
                     ins, template="(%s,%s,%s,ST_GeomFromEWKT(%s),%s,%s,%s,%s,%s,now())", fetch=True, page_size=2000)
newid = {i: x[0] for i, x in zip(keep, ids)}
for i, oid, *_ in attach: newid[i] = oid
log("new occurrences", len(ids))
execute_values(c, "INSERT INTO core.external_ids (entity_type, entity_id, source_system, source_id, match_confidence, created_by) VALUES %s",
               [("OCCURRENCE", newid[i], SRC, r["sid"], "MEDIUM" if i in attach_idx else "EXACT", TAG) for i, r in enumerate(recs)], page_size=5000)
have = collections.defaultdict(set)
if attach:
    c.execute("SELECT occurrence_id, commodity_id FROM core.occurrence_commodities WHERE is_active AND occurrence_id = ANY(%s)", ([x[1] for x in attach],))
    for oid, cid in c.fetchall(): have[oid].add(cid)
links, seen = [], set()
for i, r in enumerate(recs):
    oid = newid[i]
    for k, nm in enumerate(r["cnames"]):
        cid = COM[nm.lower()]
        if cid in have[oid] or (oid, cid) in seen: continue
        seen.add((oid, cid)); links.append((oid, cid, "SECONDARY" if (k or i in attach_idx) else "PRIMARY", True, TAG))
execute_values(c, "INSERT INTO core.occurrence_commodities (occurrence_id, commodity_id, commodity_role, is_active, created_by) VALUES %s", links, page_size=5000)
log("commodity links", len(links))
backup = []
for i, oid, dd, oname, ocom in attach:
    backup.append((oid, ocom or ""))
    c.execute("UPDATE core.occurrences SET comments = coalesce(comments || ' | ', '') || %s, modified_by = %s, modified_date = now() WHERE occurrence_id = %s",
              (recs[i]["comments"], TAG, oid))

logrows = []
mb = {"links_added": collections.defaultdict(list), "links_removed": [], "repointed": [], "dropped": [], "deactivated": []}
for i, old, dd, oname, _ in merge:
    new = newid[i]
    # sample links are distance-based; copy the MRDS links to the OMI record (skipping samples already linked to it), then remove the MRDS links
    c.execute("SELECT sample_id, occurrence_id, distance_m, is_nearest FROM geochem.sample_occurrence_links WHERE occurrence_id = %s", (old,))
    lk = c.fetchall()
    if lk:
        c.execute("""INSERT INTO geochem.sample_occurrence_links (sample_id, occurrence_id, distance_m, is_nearest)
                     SELECT sample_id, %s, distance_m, is_nearest FROM geochem.sample_occurrence_links WHERE occurrence_id = %s
                     ON CONFLICT DO NOTHING RETURNING sample_id""", (new, old))
        added = [x[0] for x in c.fetchall()]
        mb["links_added"][new] += added
        mb["links_removed"] += [[x[0], x[1], None if x[2] is None else float(x[2]), x[3]] for x in lk]
        c.execute("DELETE FROM geochem.sample_occurrence_links WHERE occurrence_id = %s", (old,))
        logrows.append(("repoint", "geochem.sample_occurrence_links", old, new, len(added), dd, oname, recs[i]["name"]))
    for tbl, pk in REPOINT:
        c.execute(f"SELECT {pk} FROM {tbl} WHERE occurrence_id = %s", (old,))
        for (pkv,) in c.fetchall():
            c.execute("SAVEPOINT rp")
            try:
                c.execute(f"UPDATE {tbl} SET occurrence_id = %s WHERE {pk} = %s", (new, pkv))
                c.execute("RELEASE SAVEPOINT rp"); mb["repointed"].append([tbl, pk, pkv, old])
            except psycopg2.errors.UniqueViolation:
                # the OMI record already has this row (e.g. the same owner from the other MRDS copy): keep one, back up and drop the duplicate
                c.execute("ROLLBACK TO SAVEPOINT rp")
                c.execute(f"SELECT row_to_json(t) FROM {tbl} t WHERE {pk} = %s", (pkv,)); mb["dropped"].append([tbl, c.fetchone()[0]])
                c.execute(f"DELETE FROM {tbl} WHERE {pk} = %s", (pkv,))
                logrows.append(("dropped_duplicate", tbl, old, new, 1, dd, oname, recs[i]["name"]))
        if any(r[3] == old and r[0] == tbl for r in mb["repointed"]): logrows.append(("repoint", tbl, old, new, sum(1 for r in mb["repointed"] if r[3] == old and r[0] == tbl), dd, oname, recs[i]["name"]))
    c.execute("SELECT external_id_id FROM core.external_ids WHERE entity_type = 'OCCURRENCE' AND entity_id = %s AND source_system = 'USGS_MRDS'", (old,))
    for (pkv,) in c.fetchall():
        c.execute("UPDATE core.external_ids SET entity_id = %s WHERE external_id_id = %s", (new, pkv)); mb["repointed"].append(["core.external_ids", "external_id_id", pkv, old])
    c.execute("UPDATE core.occurrences SET is_active = false, modified_by = %s, modified_date = now() WHERE occurrence_id = %s", (TAG, old))
    mb["deactivated"].append(old)
    logrows.append(("deactivate", "core.occurrences", old, new, 1, dd, oname, recs[i]["name"]))
log("MRDS merges: sample links moved", sum(len(v) for v in mb["links_added"].values()), "of", len(mb["links_removed"]),
    "| references repointed", len(mb["repointed"]), "| duplicate rows dropped", len(mb["dropped"]))
if not DRY:
    import json
    json.dump({**mb, "links_added": {str(k): v for k, v in mb["links_added"].items()}}, open(MERGE_BACKUP, "w", encoding="utf-8"), default=str)
for i, oid, dd, oname, _ in attach: logrows.append(("attach_external_id", SRC + ":" + recs[i]["sid"], oid, oid, 1, dd, oname, recs[i]["name"]))

# ---------------------------------------------------------------- resource statements
occ_of = {r["md"]: newid[i] for i, r in enumerate(recs)}
cat = {r.ID: r.RESOURCEMD_CATEGORY for r in rows("SELECT ID, RESOURCEMD_CATEGORY FROM RESOURCEMD_CATEGORY_LOV")}
rmd = {r.ID: r for r in rows("SELECT ID, MD_ID, ORE_ZONE, YEAR, TONNES, SOURCE, COMMENTS, CATEGORY_ID FROM RESOURCEMD")}
res, rstats = [], collections.Counter()
for r in rows("SELECT RESOURCEMD_ID, COMMODITY_CODE, GRADE, UNIT_OF_MEASURE FROM RESOURCEMD_COMMODITY"):
    m = rmd.get(r.RESOURCEMD_ID)
    if m is None: rstats["no statement"] += 1; continue
    oid = occ_of.get(m.MD_ID)
    if oid is None: rstats["record not loaded"] += 1; continue
    k = cat.get(m.CATEGORY_ID)
    if k in ("Assay", "Exhausted"): rstats[f"skipped category {k}"] += 1; continue
    nm = CMAP.get((r.COMMODITY_CODE or "").strip())
    if not nm: rstats["commodity not mapped"] += 1; continue
    gr, unit = num(r.GRADE), (r.UNIT_OF_MEASURE or "").strip()
    if gr is None or not unit or unit.startswith("BTU"): rstats["no numeric grade / unit"] += 1; continue
    if unit == "oz/T": gr, unit = gr * 34.2857, "g/t"
    unit = {"Pounds per Ton": "lb/short ton", "Carats per 100 tonnes": "ct/100 t"}.get(unit, unit)
    yr = int(m.YEAR) if m.YEAR else None
    if k in CIM: cls, std = CIM[k], ("NI 43-101 (OGS compilation)" if yr and yr >= 2001 else "Historic estimate")
    else: cls, std = OLDCAT.get(k, "Resource, category not stated"), "Historic estimate"
    cm = "; ".join(x for x in [f"OMI resource statement ({k})", f"source: {m.SOURCE.strip()}" if m.SOURCE else "",
                                f"OMI note: {m.COMMENTS.strip()[:300]}" if m.COMMENTS else "", "year only (date set to 1 January)" if yr else ""] if x)
    res.append((oid, COM[nm.lower()], cls, std, datetime.date(yr, 1, 1) if yr else None, float(m.TONNES), "t", round(gr, 6), (f"{unit} {nm}" if len(f"{unit} {nm}") <= 20 else f"{unit} {r.COMMODITY_CODE.strip()}")[:20], None, None,
                True, TAG, RSRC, (m.ORE_ZONE or "").strip()[:200] or None, f"{cm} | {CREDIT}"))
    rstats["loaded"] += 1
execute_values(c, """INSERT INTO core.resource_estimates (occurrence_id, commodity_id, classification, reporting_standard, effective_date, tonnage, tonnage_unit,
                    grade, grade_unit, contained_metal, contained_metal_unit, is_active, created_by, source_system, zone_name, comments, created_date)
                    VALUES %s""", res, template="(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,now())", page_size=2000)
log("resource rows", dict(rstats))

path = os.path.join(HERE, f"ontario_omi_merge_log_{STAMP}{'_DRY' if DRY else ''}.csv")
with open(path, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["action", "table", "old_occurrence_id", "new_occurrence_id", "rows", "distance_m", "existing_name", "omi_name"]); w.writerows(logrows)
if not DRY:
    with open(BACKUP, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["occurrence_id", "comments"]); w.writerows(backup)
log("merge log", path, len(logrows))

lic = (f"King's Printer for Ontario licence C/N 0275/26/A to Interzona.ai LLC (signed by Interzona 7 Dec 2026, countersigned {CSIGN or 'PENDING'}); "
       "free, non-exclusive, worldwide, 5 years from the last signature; reproduce in the Product only; citation + copyright legend on the same page; no Ontario logos")
for src, ds, cav in [
    (SRC, f"Ontario Mineral Inventory (OMI), {UPDATE} update",
     "Records whose only commodities are building stone, structural materials, fuels, aggregate or specimens are not loaded. OMI 'Deposit' = resource "
     "outlined by drilling and not mined (status UNKNOWN). Old USGS MRDS duplicates were merged into the OMI records; other sources' records keep their "
     "status and carry the OMI id and facts. Production records are listed in comments, not summed."),
    (RSRC, f"Ontario Mineral Inventory - reserve and resource statements, {UPDATE} update",
     "OGS compilation of company and historic statements; categories as OMI gives them (combined categories kept combined); statements before 2001 "
     "and non-CIM categories are historic estimates; grade oz/ton converted to g/t; check the cited source before relying on a figure.")]:
    c.execute("""INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required, attribution_text, is_loaded,
                 licence_status, caveats, evidence_location, evidence_date, is_active, created_by, created_date)
                 VALUES (%s,'Ontario Geological Survey (King''s Printer for Ontario)',%s,%s,NULL,true,%s,true,%s,%s,%s,%s,true,%s,now())
                 ON CONFLICT DO NOTHING""",
              (src, ds, lic, f"{CITATION}. {LEGEND}", f"Cleared: licence C/N 0275/26/A fully executed {CSIGN or '(PENDING - dry run only)'}.", cav,
               "D:\\CriticalMineralsDB\\Documents\\Licence_Evidence\\CANADA_ONTARIO_OMI\\", CSIGN or "2026-12-07", TAG))

c.execute("SELECT status, is_deposit, count(*) FROM core.occurrences WHERE created_by = %s GROUP BY 1, 2 ORDER BY 3 DESC", (TAG,)); log("new by status", c.fetchall())
c.execute("""SELECT cm.commodity_name, count(*) FROM core.occurrence_commodities oc JOIN core.commodities cm USING (commodity_id)
             WHERE oc.created_by = %s AND oc.commodity_role = 'PRIMARY' GROUP BY 1 ORDER BY 2 DESC LIMIT 12""", (TAG,)); log("primary commodities (new)", c.fetchall())
c.execute("SELECT count(*) FROM core.occurrences WHERE jurisdiction_id = %s AND is_active", (ONT,)); log("active Ontario occurrences now", c.fetchone()[0])
c.execute("SELECT classification, count(*) FROM core.resource_estimates WHERE created_by = %s GROUP BY 1 ORDER BY 2 DESC", (TAG,)); log("resources by class", c.fetchall())
if DRY:
    g.rollback(); log("DRY RUN - rolled back")
else:
    g.commit(); log("COMMITTED", TAG)
