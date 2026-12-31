"""Crustal abundance of the elements, for rarity questions (31 Dec 2026). Public domain, USGS.
core.element_abundance: abundance_ppm = USGS Professional Paper 1802, chapter A, table A1 (2017; library doc 1105, page 12) where it lists the element; otherwise the Taylor (1964)
continental-crust column of USGS Professional Paper 440-D, table 20 (Parker 1967, page D15). The three post-1957 estimates of PP 440-D are kept beside it because estimates differ.
Also sets geochem.analytes.typical_crustal_abundance from this table for elements, and clears it on oxide/carbonate/sulphide rows, which carried the element's figure.
Usage: python -X utf8 load_crustal_abundance_20261231.py --dry | --apply | --undo"""
import json, sys
from pathlib import Path
from load_gbase_grids_20261222 import connect
MODE = [a for a in sys.argv[1:] if a in ("--dry", "--apply", "--undo")]; assert len(MODE) == 1, __doc__
MODE = MODE[0]; TAG = "claude_crustal_abundance_20261231"; BACK = Path(__file__).resolve().parent / "data" / "analytes_crustal_backup_20261231.json"; SRC = "USGS_CRUSTAL_ABUNDANCE"
A1 = dict(zip("Ti Mn F Ba C Zr V Ce Nd La Y Co Sc Li Nb Ga Pr Sm Gd Dy Er Yb Hf Be Sn Eu Ta Ge Ho Tb Lu Tm In Sb Se Pd Pt Os Ir Rh Ru Te Re".split(),
              [5650, 950, 585, 425, 200, 165, 120, 66.5, 41.5, 39, 33, 25, 22, 20, 20, 19, 9.2, 7.05, 6.2, 5.2, 3.5, 3.2, 3, 2.8, 2.3, 2, 2, 1.5, 1.3, 1.2, .8, .52, .25, .2, .05, .015, .005, .0015, .001, .001, .001, .001, .0007]))
P = 1e4  # weight percent -> ppm. PP 440-D table 20: symbol: (atomic number, name, Taylor 1964, Vinogradov 1962, Mason 1958)
T20 = {"Na": (11, "Sodium", 2.36*P, 2.5*P, 2.83*P), "Mg": (12, "Magnesium", 2.33*P, 1.87*P, 2.09*P), "Al": (13, "Aluminium", 8.23*P, 8.05*P, 8.13*P), "Si": (14, "Silicon", 28.15*P, 29.5*P, 27.72*P),
       "P": (15, "Phosphorus", .105*P, .093*P, .118*P), "K": (19, "Potassium", 2.09*P, 2.5*P, 2.59*P), "Ca": (20, "Calcium", 4.15*P, 2.96*P, 3.63*P), "Ti": (22, "Titanium", .57*P, .45*P, .44*P),
       "Mn": (25, "Manganese", .095*P, .10*P, .10*P), "Fe": (26, "Iron", 5.63*P, 4.65*P, 5*P), "Li": (3, "Lithium", 20, 32, 30), "Be": (4, "Beryllium", 2.8, 3.8, 2), "B": (5, "Boron", 10, 12, 3),
       "C": (6, "Carbon", 200, 230, 320), "F": (9, "Fluorine", 625, 660, 700), "S": (16, "Sulfur", 260, 470, 520), "Cl": (17, "Chlorine", 130, 170, 200), "Sc": (21, "Scandium", 22, 10, 5), "V": (23, "Vanadium", 135, 90, 110),
       "Cr": (24, "Chromium", 100, 83, 200), "Co": (27, "Cobalt", 25, 18, 23), "Ni": (28, "Nickel", 75, 58, 80), "Cu": (29, "Copper", 55, 47, 45), "Zn": (30, "Zinc", 70, 83, 65), "Ga": (31, "Gallium", 15, 19, 15),
       "Ge": (32, "Germanium", 1.5, 1.4, 2), "As": (33, "Arsenic", 1.8, 1.7, 2), "Se": (34, "Selenium", .05, .05, .09), "Br": (35, "Bromine", 2.5, 2.1, 3), "Rb": (37, "Rubidium", 90, 150, 120), "Sr": (38, "Strontium", 375, 340, 450),
       "Y": (39, "Yttrium", 33, 29, 40), "Zr": (40, "Zirconium", 165, 170, 160), "Nb": (41, "Niobium", 20, 20, 24), "Mo": (42, "Molybdenum", 1.5, 1.1, 1), "Ru": (44, "Ruthenium", None, None, .001), "Rh": (45, "Rhodium", None, None, .001),
       "Pd": (46, "Palladium", None, .013, .01), "Ag": (47, "Silver", .07, .07, .1), "Cd": (48, "Cadmium", .2, .13, .2), "In": (49, "Indium", .1, .25, .1), "Sn": (50, "Tin", 2, 2.5, 3), "Sb": (51, "Antimony", .2, .5, .2),
       "Te": (52, "Tellurium", None, .001, .002), "I": (53, "Iodine", .5, .4, .3), "Cs": (55, "Caesium", 3, 3.7, 1), "Ba": (56, "Barium", 425, 650, 400), "La": (57, "Lanthanum", 30, 29, 18), "Ce": (58, "Cerium", 60, 70, 46),
       "Pr": (59, "Praseodymium", 8.2, 9, 6), "Nd": (60, "Neodymium", 28, 37, 24), "Sm": (62, "Samarium", 6, 8, 7), "Eu": (63, "Europium", 1.2, 1.3, 1), "Gd": (64, "Gadolinium", 5.4, 8, 6), "Tb": (65, "Terbium", .9, 4.3, .9),
       "Dy": (66, "Dysprosium", 3, 5, 5), "Ho": (67, "Holmium", 1.2, 1.7, 1), "Er": (68, "Erbium", 2.8, 3.3, 3), "Tm": (69, "Thulium", .48, .27, .2), "Yb": (70, "Ytterbium", 3, .33, 3), "Lu": (71, "Lutetium", .5, .8, .8),
       "Hf": (72, "Hafnium", 3, 1, 5), "Ta": (73, "Tantalum", 2, 2.5, 2), "W": (74, "Tungsten", 1.5, 1.3, 1), "Re": (75, "Rhenium", None, .0007, .001), "Os": (76, "Osmium", None, None, .001), "Ir": (77, "Iridium", None, None, .001),
       "Pt": (78, "Platinum", None, None, .005), "Au": (79, "Gold", .004, .0043, .005), "Hg": (80, "Mercury", .08, .083, .5), "Tl": (81, "Thallium", .45, 1, 1), "Pb": (82, "Lead", 12.5, 16, 15), "Bi": (83, "Bismuth", .17, .009, .2),
       "Th": (90, "Thorium", 9.6, 13, 10), "U": (92, "Uranium", 2.7, 2.5, 2)}
KEY = {"barite": "Ba", "fluorspar": "F", "graphite": "C", "phosphate": "P", "potash": "K", "coking_coal": None}
NOTE = {"C": "Total carbon; graphite itself is only part of it.", "K": "Potassium; potash ores are only part of it.", "P": "Phosphorus; phosphate rock is only part of it.", "F": "Fluorine; fluorspar (CaF2) is only part of it.",
        "Ba": "Barium; barite (BaSO4) is only part of it."}
g, c = connect(); fmt = lambda v: f"{v:,.4f}".rstrip("0").rstrip(".")
if MODE == "--undo":
    for a, v, u in json.loads(BACK.read_text()): c.execute("UPDATE geochem.analytes SET typical_crustal_abundance = %s, typical_crustal_abundance_unit = %s WHERE analyte_id = %s", (v, u, a))
    c.execute("DROP TABLE IF EXISTS core.element_abundance"); c.execute("DELETE FROM core.data_sources WHERE source_system = %s", (SRC,)); g.commit(); print("undone"); sys.exit()
c.execute("SELECT mineral_key, element, as_published FROM markets.critical_mineral_lists WHERE jurisdiction = 'US' AND year = 2025"); L = c.fetchall(); assert len(L) == 60
name = {v[1].lower(): k for k, v in T20.items()}; us = {}
for k, e, p in L:
    s = e or (KEY[k] if k in KEY else name[k])
    if s: us[s] = p
assert len(us) == 59 and set(A1) <= set(T20)
R = []
for s, (z, n, t, v, m) in T20.items():
    ppm, src, doc, page = (A1[s], "USGS PP 1802-A (2017), table A1", 1105, "A7") if s in A1 else (t, "USGS PP 440-D (Parker 1967), table 20, Taylor (1964)", None, "D15")
    R.append((s, n, z, round(ppm, 6), src, doc, page, *[None if x is None else round(x, 6) for x in (t, v, m)], us.get(s), NOTE.get(s)))
R.sort(key=lambda r: r[3]); usr = [r for r in R if r[10]]; assert len(usr) == 59
far = [(r[0], r[3], [x for x in r[7:10] if x]) for r in R if any(x and (x / r[3] > 3 or r[3] / x > 3) for x in r[7:10])]
c.execute("SELECT analyte_id, analyte_code, element_symbol, is_element, typical_crustal_abundance::float, typical_crustal_abundance_unit FROM geochem.analytes"); AN = c.fetchall(); V = {r[0]: r[3] for r in R}
ch = []
for a, code, sym, el, v, u in AN:
    new = V.get(code)
    old = None if v is None else v * {"%": 1e4, "ppb": 1e-3}.get(u, 1)
    if new is not None and (old is None or abs(old - new) > 1e-9 * new or u != "ppm"): ch.append((a, code, v, u, new))
    elif new is None and v is not None: ch.append((a, code, v, u, None))
print(len(R), "elements,", len(usr), "of the 60 US minerals; from PP 1802:", sum(r[5] is not None for r in usr), "from PP 440-D:", sum(r[5] is None for r in usr))
print("estimates that differ more than threefold:", far); print("analytes: filled", sum(x[2] is None for x in ch), "| changed", [(x[1], x[2], x[3], x[4]) for x in ch if x[2] is not None and x[4] is not None], "| cleared", [x[1] for x in ch if x[4] is None])
if MODE == "--dry":
    for i, r in enumerate(usr, 1): print(i, r[10], r[0], fmt(r[3]), "1802" if r[5] else "440-D")
    g.rollback(); sys.exit()
if not BACK.exists(): BACK.write_text(json.dumps([(a, v, u) for a, _, _, _, v, u in AN]))
c.execute("""CREATE TABLE core.element_abundance (element_symbol text PRIMARY KEY, element_name text NOT NULL, atomic_number int NOT NULL, abundance_ppm numeric NOT NULL, source text NOT NULL, source_document_id int, source_page text,
             taylor_1964_ppm numeric, vinogradov_1962_ppm numeric, mason_1958_ppm numeric, us_2025_critical_mineral text, note text, source_system text NOT NULL, created_by text NOT NULL)""")
c.executemany("INSERT INTO core.element_abundance VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", [(*r, SRC, TAG) for r in R])
c.execute("COMMENT ON TABLE core.element_abundance IS 'Average crustal abundance of the elements, ppm (USGS PP 1802-A table A1, else Taylor 1964 in USGS PP 440-D). Estimates vary between authors.'"); c.execute("GRANT SELECT ON core.element_abundance TO cm_app_readonly")
for a, _, _, _, n in ch: c.execute("UPDATE geochem.analytes SET typical_crustal_abundance = %s, typical_crustal_abundance_unit = %s, modified_by = %s, modified_date = now() WHERE analyte_id = %s", (n, None if n is None else "ppm", TAG, a))
c.execute("""INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required, attribution_text, is_loaded, licence_status, caveats, evidence_location, evidence_date, is_active, created_by)
             VALUES (%s, 'U.S. Geological Survey', 'Crustal abundance of the elements: Professional Paper 1802 chapter A table A1 (2017) and Professional Paper 440-D table 20 (1967)', 'US public domain (USGS-authored)',
             'https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits', false, 'U.S. Geological Survey, Professional Papers 1802-A (2017) and 440-D (1967).', true, 'public domain',
             'Averages compiled from older literature; estimates for some elements differ severalfold between authors.', 'https://pubs.usgs.gov/pp/0440d/report.pdf; https://doi.org/10.3133/pp1802A', '2026-12-31', true, %s)""", (SRC, TAG))
g.commit(); print("loaded")
