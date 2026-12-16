"""Fix implausible core.facility_capacity rows found by the 15 Dec 2026 outlier screens
(top row >10x the next for the same source/commodity/stage/unit/basis, and per-commodity single-site ceilings).

Every change is logged in core.facility_capacity_fixes (old and new value/basis/notes, reason, tag) so --undo can restore it.
Rows checked and left as they are (plausible, or ore throughput already tagged GROSS_WEIGHT) are listed in KEPT for the record.
Usage: python fix_facility_capacity_outliers_20261215.py [--dry | --undo]
"""
import sys, psycopg2
from pathlib import Path

ENV = {}
for line in (Path(__file__).resolve().parent.parent / ".env").read_text(encoding="utf-8").splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        k, v = line.split("=", 1); ENV[k.strip()] = v.strip().strip('"').strip("'")
TAG = "fix_capacity_outliers_20261215"
KEEP = object()   # leave value / basis unchanged

T = "source unit says thousand tonnes but the figure is tonnes (x1000 removed)"
FIXES = [  # (facility_capacity_id, expected source_row_id, new value (None = remove), new basis, reason)
    # USGS Latin America GIS: Argentine gold/silver, Peru cadmium, Mexico antimony, Brazil tin concentrate published as 'tmt' but in tonnes
    (26359, "AR2-2", 44, KEEP, T), (26363, "AR3-2", 12, KEEP, T), (26368, "AR10-2", 34, KEEP, T),
    (26370, "AR11-1", 11, KEEP, T), (26371, "AR11-2", 67, KEEP, T), (26372, "AR12-1", 7, KEEP, T), (26373, "AR12-2", 60, KEEP, T),
    (26376, "AR31-1", 10, KEEP, T), (26378, "AR35-1", 5, KEEP, T), (26383, "AR46-1", 2, KEEP, T), (26390, "AR53-1", 300, KEEP, T),
    (26401, "AR59-1", 3, KEEP, T), (26402, "AR59-2", 233, KEEP, T), (26410, "AR63-1", 28, KEEP, T),
    (27547, "PE77-1", 700, KEEP, T), (27380, "MX144-1", 365, KEEP, T),
    (26671, "BR155-2", 5000, KEEP, T), (26593, "BR154-3", 5000, KEEP, T), (26693, "BR181-1", 3600, KEEP, T),
    (26415, "BO2-2", 85000, KEEP, T + "; matches the 2024 Minerals Yearbook figure of 85,000 t"),
    (26367, "AR10-1", None, KEEP, "Casposo gold published as 35 'tmt'; neither 35,000 t nor 35 t fits a mine of ~1-2 t a year; removed"),
    (26422, "BO12-3", None, KEEP, "Bolivar silver published as 19,000 'tmt' (19 Mt); no reading of the figure is reliable; removed"),
    (26535, "BR18-2", KEEP, "GROSS_WEIGHT", "Araxa pyrochlore 6,000 thousand t is ore throughput, not niobium content"),
    (26652, "BR150-1", KEEP, "GROSS_WEIGHT", "Ouvidor pyrochlore 1,300 thousand t is ore throughput, not niobium content"),
    # USGS China / Indo-Pacific / SW Asia GIS: precious and minor metals published in 'kmt' / 'Thousand metric tons' but in tonnes
    (16901, "CHN0238-2", 40, KEEP, T), (24233, "IDN054-1", 90, KEEP, T), (25286, "KOR049-4", 46, KEEP, T),
    (23854, "IND545-1", 460, KEEP, T), (18688, "CHN1902-1", 100, KEEP, T), (16932, "CHN0260-1", 30, KEEP, T),
    (18438, "CHN1696-2", 100, KEEP, T + " (low confidence)"),
    (23797, "IND499-1", None, KEEP, "Karnataka gold plant published as 30 thousand t; 30 t would exceed India's whole gold output; removed"),
    (23799, "IND500-1", None, KEEP, "Karnataka gold plant published as 30 thousand t; 30 t would exceed India's whole gold output; removed"),
    (23800, "IND500-2", None, KEEP, "Karnataka processing plant silver published as 30 thousand t; unreliable; removed"),
    (17436, "CHN0698-1", KEEP, "GROSS_WEIGHT", "Lengshuijiang antimony 600 kt is ore, not antimony content"),
    (25309, "KOR066-1", KEEP, "GROSS_WEIGHT", "Gimhae 75 kt is lead-antimony alloy, not antimony content"),
    (17029, "CHN0347-1", KEEP, "GROSS_WEIGHT", "Wanshan mercury 30 kt is ore, not mercury content"),
    (24383, "IDN254-1", KEEP, "GROSS_WEIGHT", "PT Latinusa 160 kt is tinplate capacity, not tin metal"),
    # USGS Africa GIS
    (10675, "EGY047-1", 130000, KEEP, T),
    (11058, "MDG032-1", 3, KEEP, "Madagascar gold published as 3,000 t (more than world output); figure is kilograms -> 3 t"),
    (12036, "ZMB042-1", 3000, "GROSS_WEIGHT", "311,000 t is Nchanga's copper anode capacity; the footnote gives 3,000 t of copper-cobalt alloy"),
    (12173, "ZWE066-1", KEEP, "GROSS_WEIGHT", "RHA 480,000 t cannot be WO3 content (world output ~80 kt); it is ore throughput"),
    (44270, "FAC_ZWE0121_01", KEEP, "GROSS_WEIGHT", "RHA 480,000 t ore throughput, not compound weight"),
    (10377, "AGO042-1", None, KEEP, "Lunda Norte 60 million carats a year exceeds Angola's national output; removed"),
    # USGS US facilities worksheet 2026 and 2024 Minerals Yearbook
    (2076, "U816", 150, KEEP, "North Attleboro gold refinery published as 150,000 mt; figure is kilograms -> 150 t"),
    (2337, "U1215", 7.1, KEEP, "Turquoise Ridge gold published as 227 mt from Barrick 2014 report; figure is thousand troy ounces -> 7.1 t"),
    (2088, "U850", KEEP, "COMPOUND_WEIGHT", "Ogden 750,000 t is magnesium chloride product weight, not magnesium content"),
    (40463, "FAC_JPN0019_04", 15, KEEP, "Hachinohe silver published as 15,000 t (half of world output); figure is kilograms -> 15 t (low confidence)"),
    # second pass (ceiling screen after the first batch)
    *[(i, r, KEEP, "GROSS_WEIGHT", "gold concentrate tonnage, not gold content") for i, r in [(17880, "CHN1065-1"), (16986, "CHN0310-1"), (18150, "CHN1387-1"),
        (17316, "CHN0607-1"), (18716, "CHN1918-1"), (17051, "CHN0365-1"), (18475, "CHN1727-1"), (17851, "CHN1041-1")]],
    (17021, "CHN0339-1", KEEP, "GROSS_WEIGHT", "Zhangjiawan 7,000 t is mercury chemical products, not mercury content"),
    (26495, "BO71-1", 233, KEEP, "San Bartolome silver published as 233,000 t (10x world output); figure is kilograms -> 233 t"),
    (23466, "IND157-2", None, KEEP, "Hutti gold published as 560 t (Hutti produces under 2 t a year; probably thousand t of ore); removed"),
    (40800, "FAC_KGZ0025_02", None, KEEP, "Khaydarkan mercury 3,300 t would exceed world mine output; removed"),
]
KEPT = """Checked and left: Oued El Heimer lead 70 kt, Bangeli limestone 2.4 Mt, Chami quartz 200 kt, Jinchuan cobalt 2.3 kt, Columbus Pd 21.8 t,
Nui Phao and Chenzhou bismuth, Kundur/Muntok tin smelters, gold refineries (Germiston, Swiss, Perth, Metalor, Khartoum), Ulba beryllium,
Bayan Obo/Baotou rare earths, Gejiu tin, Tongren mercury, Nord-Kivu tantalum (province line), Palpala lead-silver; ore throughput rows already
GROSS_WEIGHT (Zambian copperbelt, Pilgangoora and other lithium ore, Panasqueira, Mittersill, Vares, Gold Ridge, Hutti, Ngezi/Mimosa/Unki PGM ore,
Wadley MYB ore, mica, kaolin, dimension stone)."""

dry, undo = "--dry" in sys.argv, "--undo" in sys.argv
g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm",
                     user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
c = g.cursor()
c.execute("""CREATE TABLE IF NOT EXISTS core.facility_capacity_fixes (
    fix_id serial PRIMARY KEY, facility_capacity_id int NOT NULL, source_row_id text, old_capacity numeric, old_basis text, old_notes text,
    new_capacity numeric, new_basis text, new_notes text, reason text, tag text, fixed_at timestamptz DEFAULT now())""")
c.execute("ALTER TABLE core.facility_capacity_fixes ADD COLUMN IF NOT EXISTS source_system text")  # loaders re-apply fixes by source_system + source_row_id (capacity_checks.py)
if undo:
    c.execute("""UPDATE core.facility_capacity f SET annual_capacity = x.old_capacity, capacity_basis = x.old_basis, capacity_notes = x.old_notes
                 FROM core.facility_capacity_fixes x WHERE x.tag = %s AND x.facility_capacity_id = f.facility_capacity_id""", (TAG,))
    print("restored", c.rowcount); c.execute("DELETE FROM core.facility_capacity_fixes WHERE tag = %s", (TAG,))
else:
    c.execute("SELECT facility_capacity_id FROM core.facility_capacity_fixes WHERE tag = %s", (TAG,))
    done = {r[0] for r in c.fetchall()}
    for fid, rid, val, basis, reason in FIXES:
        if fid in done: continue
        c.execute("SELECT source_row_id, annual_capacity, capacity_basis, capacity_notes, commodity_name FROM core.facility_capacity WHERE facility_capacity_id = %s", (fid,))
        srid, ov, ob, on, com = c.fetchone()
        assert srid == rid, (fid, srid, rid)
        nv = ov if val is KEEP else val
        nb = ob if basis is KEEP else basis
        old = f"was {ov:,.0f} {ob or 'no basis'}" if ov is not None else "was empty"
        nn = ((on + "; ") if on else "") + f"Interzona fix 15 Dec 2026: {reason} ({old})"
        c.execute("UPDATE core.facility_capacity SET annual_capacity = %s, capacity_basis = %s, capacity_notes = %s WHERE facility_capacity_id = %s", (nv, nb, nn, fid))
        c.execute("""INSERT INTO core.facility_capacity_fixes (facility_capacity_id, source_system, source_row_id, old_capacity, old_basis, old_notes, new_capacity, new_basis, new_notes, reason, tag)
                     SELECT %s, source_system, %s,%s,%s,%s,%s,%s,%s,%s,%s FROM core.facility_capacity WHERE facility_capacity_id = %s""", (fid, rid, ov, ob, on, nv, nb, nn, reason, TAG, fid))
        print(f"{fid}\t{rid}\t{com}\t{ov}\t{ob}\t->\t{nv}\t{nb}")
    print("fixed", len([f for f in FIXES if f[0] not in done]), "| already fixed", len(done))
if dry: g.rollback(); print("dry run - rolled back")
else: g.commit()
