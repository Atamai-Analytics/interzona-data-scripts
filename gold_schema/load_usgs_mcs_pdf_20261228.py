"""USGS Mineral Commodity Summaries 2015-2021 (PDF editions, public domain): world production by country, data years 2013-2020, into markets.usgs_production_by_country.
 Fills the gap between the historical series (to 2012) and the data releases (from 2020). Input: mcs_pdf_production_20261228.json from extract_mcs_pdfs_20261228.py.
 --dry (default) | --trial (insert, show the view, roll back) | --load | --undo.  The view markets.production_by_country already lets the newest edition win for each mineral, stage and year.
 Left out: capacity and reserves columns, manufactured abrasives (capacity only), construction sand and crushed stone (the tables only give the USA)."""
import sys, re, os, json, collections
from load_gbase_grids_20261222 import connect
HERE = os.path.dirname(os.path.abspath(__file__)); TAG = "usgs_mcs_pdf_world_20261228"; S3 = "https://d9-wret.s3.us-west-2.amazonaws.com/assets/palladium/production/"
URL = {**{y: f"{S3}mineral-pubs/mcs/mcs{y}.pdf" for y in range(2015, 2019)}, 2019: S3 + "atoms/files/mcs2019_all.pdf", 2020: "https://pubs.usgs.gov/periodicals/mcs2020/mcs2020.pdf", 2021: "https://pubs.usgs.gov/periodicals/mcs2021/mcs2021.pdf"}
C = {"ALUMINUM": ("Aluminum", "smelter"), "ARSENIC": ("Arsenic", "plant"), "BISMUTH": ("Bismuth", "refinery"), "BROMINE": ("Bromine", "plant"), "CADMIUM": ("Cadmium", "refinery"), "CEMENT": ("Cement", "plant"), "FELDSPAR AND NEPHELINE SYENITE": ("Feldspar", "mine"),
     "GALLIUM": ("Gallium", "refinery"), "GERMANIUM": ("Germanium", "refinery"), "HELIUM": ("Helium", "plant"), "INDIUM": ("Indium", "refinery"), "IRON AND STEEL": ("Iron and Steel", "plant"), "IRON ORE": ("Iron Ore", "mine"), "KYANITE AND RELATED MINERALS": ("Kyanite and Related Minerals", "mine"),
     "LIME": ("Lime", "plant"), "MAGNESIUM METAL": ("Magnesium Metal", "smelter"), "NITROGEN (FIXED)—AMMONIA": ("Nitrogen(fixed) - Ammonia", "plant"), "PUMICE AND PUMICITE": ("Pumice & Pumicite", "mine"), "SELENIUM": ("Selenium", "refinery"),
     "SILICON": ("Silicon: ferrosilicon and silicon metal", "plant"), "SULFUR": ("Sulfur", "plant"), "TALC AND PYROPHYLLITE": ("Talc and Pyrophyllite", "mine"), "TELLURIUM": ("Tellurium", "refinery"), "TITANIUM AND TITANIUM DIOXIDE": ("Titanium Sponge Metal", "plant"), "ZIRCONIUM AND HAFNIUM": ("Zirconium", "mine")}
SKIP = {"ABRASIVES (MANUFACTURED)", "SAND AND GRAVEL (CONSTRUCTION)", "STONE (CRUSHED)"}


def unit(r):
    if r["title"] == "GEMSTONES": return "thousand carats", None      # gem diamond table; the page's own unit is dollars
    if r["title"] == "ZIRCONIUM AND HAFNIUM": return "thousand metric tons", 1e3
    u = re.match(r"[\[(]?Data in (thousand metric dry tons|thousand metric tons|million metric tons|metric tons|kilograms|million carats|million cubic meters)", r["unit"]).group(1)
    return u, {"thousand metric dry tons": 1e3, "thousand metric tons": 1e3, "million metric tons": 1e6, "metric tons": 1, "kilograms": 1e-3}.get(u)


def read():
    out, st = [], collections.Counter()
    for r in json.load(open(os.path.join(HERE, "mcs_pdf_production_20261228.json"), encoding="utf-8")):
        t, h, e, n = r["title"], r["head"], r["edition"], r["name"]; tail = h.split(" / ")
        if t in SKIP: st["left out: " + t] += 1; continue
        if re.search("capacity", h, re.I) and not re.search("sponge production", h, re.I): st["capacity cells left out"] += 1; continue
        com, stage = C.get(t) or (t.title().replace("(Columbium)", "(Columbium)"), "mine"); com = {"Graphite (Natural)": com, "Garnet (Industrial)": "Garnet (industrial)", "Diamond (Industrial)": "Diamond (industrial)", "Soda Ash": "Soda ash", "Stone (Dimension)": "Stone (dimension)",
              "Sand And Gravel (Industrial)": "Sand and gravel (industrial)", "Zeolites (Natural)": "Zeolites (natural)", "Iron Oxide Pigments": "Iron oxide pigments"}.get(com, com)
        det = next((x for x in tail[::-1] if re.search("production", x, re.I) and len(x) < 60), "Production"); note = []
        if t == "BAUXITE AND ALUMINA":
            a = any(x == "Alumina" for x in tail); com, stage, det = ("Alumina", "refinery", "Alumina, refinery production - calcined equivalent weights") if a else ("Bauxite", "mine", "Bauxite, mine production")
        if t == "COPPER" and re.search("refinery", h, re.I): stage = "refinery"; det = "Refinery production"
        if t == "PLATINUM-GROUP METALS": com = "Palladium" if "Palladium" in tail else "Platinum"; det = f"Mine production: {com}"
        if t == "IRON ORE":
            if "Iron content" in tail: com = "Iron Ore (iron content)"; det = "Mine production - Iron content"
            else: det = "Mine production - Usable ore"
        if t == "IRON AND STEEL": det = "Pig iron" if "Pig iron" in tail else "Raw steel"
        if t == "CLAYS": det = next(x for x in ("Bentonite", "Fuller's earth", "Kaolin") if x in h.replace("’", "'")) + ", mine production"
        if t == "MICA (NATURAL)": det = "Mica mine production - " + ("sheet" if "Sheet" in tail else "scrap and flake")
        if t == "TITANIUM MINERAL CONCENTRATES":
            k = "all" if re.search("ilmenite and rutile", n) else r["section"] if not n.startswith("World") else ("Rutile" if "rutile" in n else "Ilmenite"); com += ": " + k; det = "Mine production: " + ("Ilmenite and rutile" if k == "all" else k)
        if t == "SODA ASH":
            det = "Mine production (natural soda ash)"
            if n.startswith("World") and "natural" not in n: stage = "plant"; det = "World total production, " + ("synthetic soda ash (rounded)" if "synthetic" in n else "natural and synthetic soda ash (rounded)")
        if t == "BORON" and "," in n: n, det = [x.strip() for x in n.split(",", 1)]
        if t == "KYANITE AND RELATED MINERALS" and "(" in n and not n.startswith(("World", "Other")): det = re.search(r"\((.*)\)", n).group(1)
        if t == "ARSENIC": det = "arsenic trioxide"
        if t == "CHROMIUM": det = "Mine production, marketable chromite ore, gross weight"
        if t == "TITANIUM MINERAL CONCENTRATES": det += ", TiO2 content"
        if t == "HELIUM" and n.startswith("United States ("): det = "Production, " + re.search(r"\((.*)\)", n).group(1)
        if t == "IRON ORE" and e < 2017: note.append("this edition counts China in crude ore, so the world total is much higher than in later editions, which use usable ore")
        if t == "BISMUTH" and e < 2018: stage = "mine"
        if t == "MAGNESIUM COMPOUNDS" and e < 2017: note.append("in magnesium content; later years are in magnesium oxide (MgO) content, so the two are not comparable")
        if t == "SILICON": det = "silicon content of combined totals for ferrosilicon and silicon metal production"
        u, f = unit(r); raw = r["raw"]; v = raw.lstrip("*").replace(",", ""); val = kd = tx = None; ft = "; ".join(x.strip() for x in r["notes"])
        if raw.startswith("*"): note.append("corrected by the USGS after first publication")
        if re.fullmatch(r"\d*\.?\d+", v): val, kd = float(v), "number"
        elif v in ("—", "–", "-"): val, kd, tx = 0.0, "none", "—"
        elif v.upper() == "W": kd, tx = "withheld", "W"
        elif v.upper() == "NA": kd, tx = "not available", "NA"
        elif v.upper() == "XX": kd, tx = "not applicable", "XX"
        elif v.startswith("<") or re.search("less than", ft, re.I): kd, tx = "less_than_half_unit", raw if v[0] == "<" else "less than half a unit"
        else: kd, tx = "text", "see note"
        if n.startswith("World") and re.search(r"exclud\w* U\.?S|exclud\w* .{0,40}United States|does not include U\.?S", ft, re.I): note.append("world total leaves out US production")
        if ft: note.append("USGS footnote: " + ft[:330])
        if r["est"]: note.append("USGS estimate")
        out.append([com, stage, det[:150], True, n, r["year"], val, u, val * f if val is not None and f else None, kd, tx, "; ".join(note) or None, f"MCS {e}", f"mcs{e}.pdf, p. {r['page']} of the file"])
    return out, st


g, c = connect(); g.rollback()
if "--undo" in sys.argv:
    c.execute("DELETE FROM markets.usgs_production_by_country WHERE created_by = %s", (TAG,)); n = c.rowcount; c.execute("DELETE FROM core.data_sources WHERE created_by = %s", (TAG,)); g.commit(); print("UNDONE", n); sys.exit()
WRITE = "--load" in sys.argv or "--trial" in sys.argv
if not WRITE: g.set_session(readonly=True)
c.execute("SELECT alias_lower, iso3 FROM core.country_aliases"); AL = dict(c.fetchall()); BAD = set()


FIX = {"Guadaloupe": "Guadeloupe", "Austraila": "Australia"}


def place(n):
    n = FIX.get(n, n)
    if n == "Morocco and Western Sahara": return n, "MAR", "country"
    if n.replace("’", "'") == "Cote d'Ivoire": return "Côte d’Ivoire", "CIV", "country"
    if re.match("world", n, re.I): return "World", None, "world"
    if re.match(r"other( countr|$)", n, re.I): return n, None, "other"
    b = n if n.lower() in AL else re.sub(r"\s*\(.*\)$", "", n); i = AL.get(b.lower()) or AL.get(b.split(",")[0].lower())
    if not i: BAD.add(n)
    return b, i, "country"


R, st = read(); R = [r[:4] + list(place(r[4])) + r[5:] for r in R]
# totals: say so where the countries printed do not add up to the printed total (misprints in the source)
G = collections.defaultdict(list)
for r in R: G[r[12 + 2], r[0], r[1], r[2] if r[0] not in ("Boron", "Kyanite and Related Minerals", "Helium") else "", r[7]].append(r)
for k, v in G.items():
    w = [r for r in v if r[6] == "world" and r[8]]; o = sum(r[8] or 0 for r in v if r[6] != "world")
    if w and o and abs(o - w[0][8]) > .08 * w[0][8] and abs(o - w[0][8]) > 2: w[0][13] = "; ".join(filter(None, [w[0][13], f"the places listed add up to {o:,.0f}, not {w[0][8]:,.0f}, in the source"])); print("total does not add up:", k, o, w[0][8])
dup = [k for k, n in collections.Counter((r[14], r[0], r[1], r[2], r[4], r[7]) for r in R).items() if n > 1]
c.execute("SELECT DISTINCT commodity, stage FROM markets.usgs_production_by_country WHERE edition = 'MCS 2022'"); HELD = set(c.fetchall())
print("rows", len(R), dict(collections.Counter(r[11] for r in R)), "| countries", len({r[5] for r in R if r[5]}), "| by year", dict(sorted(collections.Counter(r[7] for r in R).items()))); print("left out", dict(st)); print("names without a code", BAD, "| duplicates", dup[:6], len(dup))
print("not among the held names:", sorted({(r[0], r[1]) for r in R} - HELD)); print("held but not here:", sorted(HELD - {(r[0], r[1]) for r in R}))
# continuity: the same mineral, country and year in the next edition; 2020 also against MCS 2022 already held
c.execute("SELECT edition, commodity, stage, country, iso3, place_kind, year, value_t, value, detail FROM markets.usgs_production_by_country WHERE edition = 'MCS 2022' AND year = 2020 AND value > 0")
X = collections.defaultdict(float)
for r in R:
    if r[8]: X[int(r[14][4:]), r[0], r[1], r[5] or r[6], r[7]] += (r[10] or r[8])
for r in c.fetchall(): X[2022, r[1], r[2], r[4] or r[5], r[6]] += float(r[7] or r[8])
D = collections.defaultdict(list)
for (e, a, b, p, y), v in X.items():
    q = X.get((e + 1, a, b, p, y))
    if q: D[e + 1, a, b].append((p, v, q))
al = [q / v for z in D.values() for _, v, q in z]; print("same year in two editions:", len(al), "pairs; within 10%:", sum(.9 < x < 1.11 for x in al), "; within 50%:", sum(.5 < x < 2 for x in al))
for k, z in sorted(D.items()):
    w = [q / v for p, v, q in z if p == "world"]; big = [(p, round(v), round(q)) for p, v, q in z if p not in ("world", "other") and not .2 < q / v < 5 and max(v, q) > .02 * max(max(a, b) for _, a, b in z)]
    if (w and not .8 < w[0] < 1.25) or big: print("  check", k, "world x", [round(x, 2) for x in w], big)
if not WRITE: print("DRY RUN: nothing written"); g.close(); sys.exit()
from psycopg2.extras import execute_values
c.execute("SELECT count(*) FROM markets.usgs_production_by_country WHERE created_by = %s", (TAG,)); assert c.fetchone()[0] == 0, "already loaded"
c.execute("SELECT count(*) FROM markets.production_by_country WHERE year >= 2020 OR year <= 2012"); before = c.fetchone()[0]
execute_values(c, "INSERT INTO markets.usgs_production_by_country (commodity, stage, detail, is_total, country, iso3, place_kind, year, value, unit, value_t, value_kind, value_text, note, edition, source_file, created_by) VALUES %s", [r + [TAG] for r in R], page_size=2000)
for y in range(2015, 2022):
    c.execute("INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required, attribution_text, is_loaded, licence_status, caveats, evidence_location, evidence_date, is_active, created_by, created_date) VALUES (%s,'U.S. Geological Survey',%s,'US public domain (USGS-authored)',%s,false,'U.S. Geological Survey',true,'Cleared: USGS-authored',%s,%s,now(),true,%s,now())",
              (f"USGS_MCS_{y}_WORLD", f"Mineral Commodity Summaries {y}: world production by country, {y - 2} and {y - 1}", URL[y], "Read from the PDF tables; the later year is an estimate and later editions revise these figures", f"D:/CriticalMineralsDB/USA/MCS_2015_2021/mcs{y}.pdf", TAG))
c.execute("SELECT count(*) FROM markets.production_by_country WHERE year >= 2020 OR year <= 2012"); print("view rows outside 2013-2019 before/after:", before, c.fetchone()[0])
c.execute("SELECT year, string_agg(DISTINCT edition, ' + '), count(*), count(DISTINCT commodity), count(DISTINCT iso3) FROM markets.production_by_country WHERE year BETWEEN 2013 AND 2020 GROUP BY 1 ORDER BY 1"); print(*c.fetchall(), sep="\n")
c.execute("SELECT commodity, country, year, value, unit FROM markets.production_by_country WHERE (commodity, coalesce(iso3, 'WLD')) IN (('Cobalt', 'COD'), ('Lithium', 'AUS'), ('Rare Earths', 'CHN'), ('Rare Earths', 'MMR'), ('Nickel', 'IDN')) AND stage = 'mine' AND year BETWEEN 2012 AND 2021 ORDER BY 1, 2, 3")
S = collections.defaultdict(list); [S[r[0], r[1], r[4]].append((r[2], float(r[3]) if r[3] is not None else None)) for r in c.fetchall()]; print(*S.items(), sep="\n")
if "--load" not in sys.argv: g.rollback(); print("TRIAL ROLLED BACK: nothing kept"); sys.exit()
g.commit(); print("LOADED")
