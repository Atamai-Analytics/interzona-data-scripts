"""Mineral-exporting ports of Africa -> interzona_cm, tied to the mines that feed them (26 Dec 2026; user approved after review).

Padilla and others, 2021, https://doi.org/10.5066/P97EQWXP (USGS data release, no use constraints), layer AFR_Infra_Transport_Ports: 81 ports, 213 port x product rows (oil-and-gas rows left out).
Goes into the tables of load_lac_ports_20261223.py. DIFFERENCE: these figures are port CAPACITY, kept in capacity_value / capacity_unit / capacity_note, never in tonnage_kt.
likely_import = USGS lists the product as an export but it looks like an import (our judgement): kept out of the graph.
Links, reasons and import flags: data/african_ports_20261226.json (review workbook african_ports_review_20261226.xlsx).
  python load_african_ports_20261226.py --dry | (none) | --undo      (then build_knowledge_graph.py)
NB load_lac_ports_20261223.py --undo drops the shared tables, this set included.
"""
import json, os, re, sys
from psycopg2.extras import execute_values
from load_gbase_grids_20261222 import connect
from load_lac_ports_20261223 import slug
sys.stdout.reconfigure(encoding="utf-8")
D = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "african_ports_20261226.json"), encoding="utf-8"))
TAG = "african_ports_20261226"; SRC = "USGS_AFRICA_PORTS_2021"
CREDIT = "Padilla, A.J., and others, 2021, Compilation of Geospatial Data (GIS) for the Mineral Industries and Related Infrastructure of Africa: U.S. Geological Survey data release, https://doi.org/10.5066/P97EQWXP"
DDL = """
ALTER TABLE core.export_ports ADD COLUMN alt_names text;
ALTER TABLE markets.port_exports ADD COLUMN capacity_value numeric, ADD COLUMN capacity_unit text, ADD COLUMN capacity_note text, ADD COLUMN likely_import boolean NOT NULL DEFAULT false;
COMMENT ON TABLE core.export_ports IS '155 ports that export minerals: 74 in Latin America and the Caribbean (source_system USGS_LAC_PORTS_2016, about 2010-2016) and 81 in Africa (USGS_AFRICA_PORTS_2021, about 2019). Oil-and-gas-only ports are left out. position_suspect marks positions that look wrong. What each port ships: markets.port_exports. Other regions are NOT covered: say so instead of implying a country has no ports.';
COMMENT ON TABLE markets.port_exports IS 'Mineral products shipped through each port in core.export_ports. LATIN AMERICA: tonnage_kt = estimated annual thousand metric tons, about 2010-2016. AFRICA: no tonnages; capacity_value + capacity_unit = estimated annual port CAPACITY, about 2019 - never compare or add the two. likely_import = listed by USGS as an export but probably an import (Interzona judgement): say so or leave out. Do not add concentrate and metal, or gross and contained tonnages. mineral = knowledge-graph mineral key. destination_iso3 lists only named countries. feed_source as published; matched mines: markets.port_export_sources.';
COMMENT ON TABLE markets.port_export_sources IS 'Which mine, plant or project feeds a port product. link_basis: named = USGS names it; group = USGS names a company, operator or area and this is one of its operations; inferred = USGS names no mine and this is our inference (say so); not_linked = named by USGS but no reliable record, or the statement contradicts itself (note). distance_km = straight line port to site. Period about 2010-2016 (Latin America), about 2019 (Africa).';
"""
UNDO = """DELETE FROM markets.port_export_sources WHERE created_by=%(t)s; DELETE FROM markets.port_exports WHERE created_by=%(t)s; DELETE FROM core.export_ports WHERE created_by=%(t)s;
DELETE FROM core.data_sources WHERE source_system=%(s)s; ALTER TABLE core.export_ports DROP COLUMN alt_names;
ALTER TABLE markets.port_exports DROP COLUMN capacity_value, DROP COLUMN capacity_unit, DROP COLUMN capacity_note, DROP COLUMN likely_import;"""
ISO = {"Côte d’Ivoire": ("CIV", "Côte d'Ivoire"), "Réunion (France)": ("REU", "Réunion")}
NOTE = {"SLp03a": "Published capacity, 20,000 million metric tons, is impossible (probably 20 million); no number kept.", "EGp04a": "Published figure is container capacity (2.6 million TEU), not mineral tonnage; no number kept."}
DEST = {"United States": "USA", "Canada": "CAN", "Belgium": "BEL", "China": "CHN", "India": "IND", "Turkey": "TUR", "Burkina Faso": "BFA", "Ghana": "GHA", "Benin": "BEN"}
MIN = {"Copper": "copper", "Diamonds": "diamond", "Diamond": "diamond", "Uranium": "uranium", "Gypsum": "gypsum", "Salt": "salt", "Sulfur": "sulfur", "Aluminum": "aluminium", "Coal": "coal", "Gold": "gold", "Zinc": "zinc", "Silver": "silver",
       "Manganese": "manganese", "Titanium": "titanium", "Fluorspar": "fluorspar", "Quartz": "quartz", "Chromium": "chromium", "Graphite": "graphite", "Nickel": "nickel", "Cobalt": "cobalt", "Barium": "barite", "Tantalum": "tantalum", "Tin": "tin",
       "Columbite": "niobium", "Lead": "lead", "Heavy Mineral Sands": "mineral_sands", "Mineral Sands": "titanium"}
FORM = [("Iron and Steel", r"Iron Ore|Magnetite", "iron_ore"), ("Fertilizer", r"Potash, Urea", None), ("Fertilizer", r"^Potash$", "potash"), ("Fertilizer", r"Phosph", "phosphate"), ("Ferroalloys", r"^Ferromanganese", "manganese"), ("Ferroalloys", r"^Ferrochrome", "chromium"),
        ("Sand", r"Silica", "silica_sand")]


def clean(v): return None if v in (None, "", "NA", "Unspecified") else " ".join(v.split())


def mineral(r):
    com, form = r["DsgAttr03"], r["DsgAttr04"] or ""
    return next((k for c, rx, k in FORM if c == com and re.search(rx, form)), MIN.get(com))


def main():
    g, c = connect(); c.execute("SET lock_timeout='15s'")
    if "--undo" in sys.argv: c.execute(UNDO, {"t": TAG, "s": SRC}); g.commit(); print("UNDONE"); return
    c.execute(DDL)
    c.execute("SELECT name, iso_code3 FROM core.jurisdictions WHERE level='COUNTRY' AND iso_code3 IS NOT NULL"); iso = dict(c.fetchall())
    ports, exp = {}, []
    for r in D["rows"]:
        e = r["DsgAttr01"]; ci, cn = ISO.get(r["Country"]) or (iso[r["Country"]], r["Country"]); pid = f"{ci}-{slug(r['FeatureNam'].lower().replace('ô', 'o'))}"
        la, lo = float(r["Latitude"]), float(r["Longitude"]); own, op = clean(r["OwnerName"]), clean(r["OperateNam"])
        p = (pid, clean(r["FeatureNam"]), ci, cn, clean(r["ADM1"]), own, clean(r["DsgAttr10"]), clean(r["DsgAttr10"]) is not None, la, lo, lo, la, False, "Approximate position (USGS)." if r["LocConfid"] == "A" else None, r["FeatureUID"], SRC, TAG, clean(r["NameVar"]))
        assert ports.setdefault(pid, p)[14] == r["FeatureUID"], p
        q = float(r["DsgAttr05"]); q = None if q == -999 or e in NOTE else q; dest = clean(r["DsgAttr09"]); note = [NOTE.get(e), f"Terminal operator: {op}." if op else None]
        if e in D["likely_import"]: note.append(f"Listed by USGS as an export, but probably an import ({D['likely_import'][e]}): Interzona judgement.")
        exp.append((e, pid, mineral(r), r["DsgAttr03"], clean(r["DsgAttr04"]), " ".join(x for x in note if x) or None, dest, [DEST[w] for w in re.split(r",\s*|\s+and\s+", dest or "") if w in DEST], clean(r["DsgAttr08"]), clean(r["InfSource1"]), SRC, TAG,
                    q, clean(r["DsgAttr06"]).replace("Metrict", "Metric") if q is not None else None, clean(r["DsgAttr07"]) if q is not None else None, e in D["likely_import"]))
    assert len(ports) == 81 and len(exp) == 213 == len({x[0] for x in exp}), (len(ports), len(exp))
    execute_values(c, "INSERT INTO core.export_ports (port_id,name,country_iso3,country_name,admin1,owner_operator,world_port_index,in_world_port_index,lat,lon,geom,position_suspect,position_note,source_facility_id,source_system,created_by,alt_names) VALUES %s", list(ports.values()),
                   template="(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326),%s,%s,%s,%s,%s,%s)")
    execute_values(c, "INSERT INTO markets.port_exports (export_id,port_id,mineral,commodity,product_form,value_note,destinations,destination_iso3,feed_source,source_ids,source_system,created_by,capacity_value,capacity_unit,capacity_note,likely_import) VALUES %s", exp,
                   template="(%s,%s,%s,%s,%s,%s,%s,%s::text[],%s,%s,%s,%s,%s,%s,%s,%s)")
    feed = {x[0]: x[8] for x in exp}; op = {r["DsgAttr01"]: clean(r["OperateNam"]) for r in D["rows"]}
    src = [(e, feed[e] or op[e] or "Not named", int(t[1:]) if t[0] == "o" else None, int(t[1:]) if t[0] == "p" else None, b, n or None, TAG) for e, t, b, n in D["links"]] + [(e, feed[e], None, None, "not_linked", w, TAG) for e, w in D["not_linked"].items()]
    execute_values(c, "INSERT INTO markets.port_export_sources (export_id,feed_name,occurrence_id,project_id,link_basis,note,created_by) VALUES %s", src)
    c.execute("""UPDATE markets.port_export_sources s SET distance_km = (SELECT round((ST_Distance(p.geom::geography, coalesce(o.geog, j.geom::geography))/1000)::numeric, 0) FROM markets.port_exports e JOIN core.export_ports p USING (port_id)
                 LEFT JOIN core.occurrences o ON o.occurrence_id = s.occurrence_id LEFT JOIN core.projects j ON j.project_id = s.project_id WHERE e.export_id = s.export_id) WHERE s.created_by = %s AND s.link_basis <> 'not_linked'""", (TAG,))
    c.execute("""INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required, attribution_text, is_loaded, licence_status, caveats, evidence_location, evidence_date)
                 VALUES (%s, 'U.S. Geological Survey', 'Mineral exporting ports of Africa (2021 release, about 2019)', 'U.S. public domain (USGS data release; metadata: no access or use constraints)', 'https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits', false, %s, true, 'OK', %s, %s, '2026-12-26')""",
              (SRC, CREDIT, "Figures are port capacity, not tonnage shipped; not comprehensive; some products listed as exports look like imports (flagged).", "D:/CriticalMineralsDB/Africa/download_20261110/Africa_GIS_Metadata.xml"))
    for t, s in [("ports/exports/capacity", "SELECT source_system, count(DISTINCT port_id), count(*), count(capacity_value), count(tonnage_kt), sum(likely_import::int), count(mineral) FROM markets.port_exports GROUP BY 1"), ("links", "SELECT created_by, link_basis, count(*), count(distance_km) FROM markets.port_export_sources GROUP BY 1,2 ORDER BY 1,2"),
                 ("no mineral", f"SELECT commodity, string_agg(DISTINCT coalesce(product_form,'-'), ' / ') FROM markets.port_exports WHERE created_by='{TAG}' AND mineral IS NULL GROUP BY 1"), ("minerals", f"SELECT mineral, count(*) FROM markets.port_exports WHERE created_by='{TAG}' GROUP BY 1 ORDER BY 2 DESC"),
                 ("destinations", f"SELECT DISTINCT destinations, destination_iso3 FROM markets.port_exports WHERE created_by='{TAG}' AND destinations IS NOT NULL")]:
        c.execute(s); print("==", t); [print("  ", *x, sep=" | ") for x in c.fetchall()]
    if "--dry" in sys.argv: g.rollback(); print("DRY - rolled back")
    else: g.commit(); print("COMMITTED")


if __name__ == "__main__": main()
