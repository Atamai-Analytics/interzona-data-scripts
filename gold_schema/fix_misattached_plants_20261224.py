"""USGS 2024 Minerals Yearbook rows attached to the wrong plant because the names were alike, and four export ports with wrong coordinates (24 Dec 2026).

  Pilares     (1228263) is a wollastonite mine near Hermosillo; three rows are Grupo Mexico's copper mine, smelter and SX-EW plant at La Caridad, 170 km away
  Nordenham   (446725)  is the Kronos titanium pigment plant; four rows are Glencore's zinc smelter
  Kemerton    (324522)  held the silica-sand dredge as well as the lithium refinery; the sand rows go to the silica-sand mine
  Ports       region of Caleta Coloso; Ventanas, Guaiba Island, Puerto Morro Redondo, Rio Cordoba: GeoNames point instead of the published one, which stays in position_note
Capacity figures are not changed, only the record they belong to.

  python fix_misattached_plants_20261224.py --dry | (none) | --undo      then build_facility_clusters.py ; build_facility_supersede.py ; build_knowledge_graph.py
"""
import sys
from fix_myb2024_state_20261223 import connect

TAG = "fix_misattached_plants_20261224"
DRY, UNDO = "--dry" in sys.argv, "--undo" in sys.argv
CAP = {"FAC_MEX0057_01": (1228263, 347648), "FAC_MEX0073_01": (1228263, 348026), "FAC_MEX0081_01": (1228263, 1228308), "FAC_AUS0268_01": (324522, 785128),
       **{f"FAC_DEU0049_0{i}": (446725, 570061) for i in range(1, 5)}}
OWN = {61780: (1228263, 347648), 61781: (1228263, 347648), 59327: (446725, 570061), 59328: (446725, 570061), 55275: (324522, 785128), 55276: (324522, 785128), 55277: (324522, 785128)}
OWN_COPY = {61780: (348026, 1228308), 61781: (348026, 1228308)}  # Grupo Mexico also owns the smelter and SX-EW plant
DROP = {1228263: {"Cu": 1106}, 446725: {"Cd": 1082, "Pb": 1108, "Zn": 1109, "S": 1153}}  # commodities that came only with the moved rows
GAIN = {570061: {"Pb": 1108, "S": 1153}}
NOTE = {1228263: "The 2024 copper figures and Grupo Mexico ownership once shown here belong to the Pilares copper mine at La Caridad (occurrence 347648) and were moved.",
        446725: "The 2024 zinc, lead, cadmium and sulphur figures and Glencore ownership once shown here belong to the Nordenham zinc smelter (occurrence 570061) and were moved.",
        324522: "The 2024 silica-sand figure and its owners were moved to Kemerton Silica Sand (occurrence 785128); the lithium hydroxide refinery figures stay here.",
        347648: "2024 copper mine capacity (USGS facility MEX0057, shared with La Caridad) moved here from occurrence 1228263.",
        348026: "2024 smelter capacity (USGS facility MEX0073) moved here from occurrence 1228263.", 1228308: "2024 SX-EW capacity (USGS facility MEX0081) moved here from occurrence 1228263.",
        570061: "2024 figures (USGS facility DEU0049, Nordenham Smelter) moved here from occurrence 446725.", 785128: "2024 silica-sand capacity (USGS facility AUS0268) moved here from occurrence 324522."}
PORTS = {"CHL-ventanas": (-32.752, -70.485, -32.74585, -71.48079, None, "GeoNames 3868482 Las Ventanas; the published longitude is one degree too far east"),
         "BRA-guaiba-island": (-30.135, -51.311, -23.00351, -44.03814, "Rio de Janeiro", "GeoNames 3462009 Ilha Guaíba, Sepetiba Bay; USGS placed it at Guaíba in Rio Grande do Sul, but its operator MBR ships from Sepetiba Bay"),
         "MEX-puerto-morro-redondo": (28.0184, -114.1021, 28.03133, -115.18594, None, "GeoNames 3988865 Morro Redondo, Cedros Island; the published longitude is one degree too far east"),
         "COL-sociedad-portuaria-rio-cordoba": (11.2516, -74.2187, 11.03665, -74.24257, None, "GeoNames 3685883 mouth of the Río Córdoba near Ciénaga (approximate, not the pier); USGS placed it at Santa Marta")}
REGION = {"CHL-caleta-coloso": ("Arica y Parinacota", "Antofagasta", "Region corrected 24 Dec 2026: USGS published Arica y Parinacota, but its own coordinates are in Antofagasta.")}
BAK = {k: f"core.misattached_{k}_bak_20261224" for k in ("capacity", "ownership", "commodities", "occurrences", "ports")}
OCC = sorted(NOTE)


def one(c, what):
    if c.rowcount != 1: sys.exit(f"{what}: expected 1 row, got {c.rowcount} - nothing written")


def apply(c):
    c.execute("SELECT to_regclass(%s)", (BAK["capacity"],))
    if c.fetchone()[0]: sys.exit("already applied (run --undo first)")
    c.execute(f"CREATE TABLE {BAK['capacity']} AS SELECT * FROM core.facility_capacity WHERE source_system = 'USGS_MYB2024' AND source_row_id = ANY(%s)", (list(CAP),))
    c.execute(f"CREATE TABLE {BAK['ownership']} AS SELECT * FROM core.occurrence_ownership WHERE ownership_id = ANY(%s)", (list(OWN),))
    c.execute(f"CREATE TABLE {BAK['commodities']} AS SELECT * FROM core.occurrence_commodities WHERE occurrence_id = ANY(%s)", (OCC,))
    c.execute(f"CREATE TABLE {BAK['occurrences']} AS SELECT occurrence_id, commodities, comments, modified_by, modified_date FROM core.occurrences WHERE occurrence_id = ANY(%s)", (OCC,))
    c.execute(f"CREATE TABLE {BAK['ports']} AS SELECT * FROM core.export_ports WHERE port_id = ANY(%s)", ([*PORTS, *REGION],))
    for t in BAK.values(): c.execute(f"COMMENT ON TABLE {t} IS %s", (f"{TAG}: before the fix; restore with {TAG}.py --undo",))
    for row, (a, b) in CAP.items():
        c.execute("UPDATE core.facility_capacity SET occurrence_id = %s WHERE source_system = 'USGS_MYB2024' AND source_row_id = %s AND occurrence_id = %s", (b, row, a)); one(c, row)
    for i, (a, b) in OWN.items():
        c.execute("UPDATE core.occurrence_ownership SET occurrence_id = %s WHERE ownership_id = %s AND occurrence_id = %s", (b, i, a)); one(c, i)
    for i, occs in OWN_COPY.items():
        for o in occs:
            c.execute("""INSERT INTO core.occurrence_ownership (occurrence_id, owner_name, company_id, ownership_role, share_pct, as_of_year, source_system, footnote, is_active, created_by)
                         SELECT %s, owner_name, company_id, ownership_role, share_pct, as_of_year, source_system, footnote, true, %s FROM core.occurrence_ownership WHERE ownership_id = %s""", (o, TAG, i)); one(c, (i, o))
    for o, cs in DROP.items():
        for sym, cid in cs.items():
            c.execute("DELETE FROM core.occurrence_commodities WHERE occurrence_id = %s AND commodity_id = %s AND created_by = 'migration_usgs_myb2024_20261111'", (o, cid)); one(c, (o, sym))
            c.execute("UPDATE core.occurrences SET commodities = array_remove(commodities, %s) WHERE occurrence_id = %s", (sym, o))
    for o, cs in GAIN.items():
        for sym, cid in cs.items():
            c.execute("INSERT INTO core.occurrence_commodities (occurrence_id, commodity_id, commodity_role, is_active, created_by) VALUES (%s, %s, 'SECONDARY', true, %s)", (o, cid, TAG))
            c.execute("UPDATE core.occurrences SET commodities = (SELECT array_agg(x ORDER BY x) FROM unnest(array_append(commodities, %s)) x) WHERE occurrence_id = %s", (sym, o))
    for o, note in NOTE.items():
        c.execute("UPDATE core.occurrences SET comments = concat_ws(E'\\n', nullif(comments, ''), %s), modified_by = %s, modified_date = now() WHERE occurrence_id = %s AND is_active", (f"CORRECTED (24 Dec 2026): {note}", TAG, o)); one(c, o)
    for p, (a, b, la, lo, adm, why) in PORTS.items():
        c.execute("""UPDATE core.export_ports SET lat = %s, lon = %s, geom = ST_SetSRID(ST_MakePoint(%s, %s), 4326), admin1 = coalesce(%s, admin1), position_suspect = false, position_note = %s
                     WHERE port_id = %s AND abs(lat - %s) < 0.0001 AND abs(lon - %s) < 0.0001""", (la, lo, lo, la, adm, f"Position corrected 24 Dec 2026 (USGS published {a}, {b}): {why}.", p, a, b)); one(c, p)
    for p, (a, b, note) in REGION.items():
        c.execute("UPDATE core.export_ports SET admin1 = %s, position_note = %s WHERE port_id = %s AND admin1 = %s", (b, note, p, a)); one(c, p)
    c.execute(f"GRANT SELECT ON {', '.join(BAK.values())} TO cm_app_readonly")
    print(len(CAP), "capacity rows,", len(OWN), "owner rows moved;", len(PORTS), "ports corrected")


def undo(c):
    c.execute("SELECT to_regclass(%s)", (BAK["capacity"],))
    if not c.fetchone()[0]: sys.exit("nothing to undo")
    c.execute(f"UPDATE core.facility_capacity t SET occurrence_id = b.occurrence_id FROM {BAK['capacity']} b WHERE b.facility_capacity_id = t.facility_capacity_id"); print("capacity", c.rowcount)
    c.execute("DELETE FROM core.occurrence_ownership WHERE created_by = %s", (TAG,))
    c.execute(f"UPDATE core.occurrence_ownership t SET occurrence_id = b.occurrence_id FROM {BAK['ownership']} b WHERE b.ownership_id = t.ownership_id"); print("owners", c.rowcount)
    c.execute("DELETE FROM core.occurrence_commodities WHERE created_by = %s", (TAG,))
    c.execute(f"INSERT INTO core.occurrence_commodities OVERRIDING SYSTEM VALUE SELECT * FROM {BAK['commodities']} b WHERE NOT EXISTS (SELECT 1 FROM core.occurrence_commodities t WHERE t.occurrence_commodity_id = b.occurrence_commodity_id)"); print("commodities", c.rowcount)
    c.execute(f"UPDATE core.occurrences t SET commodities = b.commodities, comments = b.comments, modified_by = b.modified_by, modified_date = b.modified_date FROM {BAK['occurrences']} b WHERE b.occurrence_id = t.occurrence_id AND t.modified_by = %s", (TAG,)); print("occurrences", c.rowcount)
    c.execute(f"UPDATE core.export_ports t SET lat = b.lat, lon = b.lon, geom = b.geom, admin1 = b.admin1, position_suspect = b.position_suspect, position_note = b.position_note FROM {BAK['ports']} b WHERE b.port_id = t.port_id"); print("ports", c.rowcount)
    c.execute(f"DROP TABLE {', '.join(BAK.values())}")


if __name__ == "__main__":
    g, c = connect()
    (undo if UNDO else apply)(c)
    if DRY: g.rollback(); print("DRY - rolled back")
    else: g.commit(); print("COMMITTED")
