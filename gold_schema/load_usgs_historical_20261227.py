"""USGS historical production and US supply statistics.
 markets.usgs_historical_statistics  Data Series 140: world production and US production, trade, stocks, consumption by year (unit values are already in markets.prices)
 markets.usgs_production_by_country  Data Series 896 (Al, bauxite, alumina, Cd, Cu, Pb; 1990-2011/12) and the MCS 2025 world tables (2023, 2024)
 markets.production_by_country       VIEW: one current figure per commodity / stage / country / year; newest edition wins (MCS 2026 from markets.mcs_world_raw)
 --dry (read only) | --load | --undo          Values are never filled in: W, NA and 'less than' stay as text with value NULL."""
import sys, os, re, glob, csv, io, zipfile, collections
import openpyxl
from load_gbase_grids_20261222 import connect
TAG = "usgs_historical_20261227"
A, B = "D:/CriticalMineralsDB/Documents/Market data/prices/usgs_ds140/", "D:/CriticalMineralsDB/USA/USGS_HISTORICAL_20261227/"
Z = "D:/CriticalMineralsDB/Documents/Downloads 23-12-2026/World_Data_Release_MCS_2025.zip"
# what the world series counts, from the notes document embedded in each workbook (own words); 'sm' = stage
W = {
 "Cesium": ("mine", "estimated cesium-bearing material; world data only 1961-77"), "Antimony": ("mine", "antimony content; US output left out of the total 1985-92 and from 2000"),
 "Arsenic": ("plant", "arsenic trioxide as arsenic content"), "Barite": ("mine", "crude barite, gross weight"), "Beryllium": ("mine", "beryllium content; US output left out 1964-67 and 1969-79"),
 "Bismuth": ("mine", "bismuth content of mine output, US left out 1912-21 and from 1972; none after 2013; the separate refinery series also excludes the US"),
 "Chromium": ("mine", "chromium content estimated from chromite ore"), "Cobalt": ("mine", "cobalt content; former Soviet Union left out before 1961"), "Fluorspar": ("mine", "fluorspar, gross weight"),
 "Gallium": ("refinery", "refined gallium, USGS estimate"), "Germanium": ("refinery", "germanium metal from refineries"), "Graphite (Natural)": ("mine", "natural graphite, gross weight"),
 "Indium": ("refinery", "smelter output 1972-74, refined indium from 1975; US left out"), "Lithium": ("mine", "GROSS WEIGHT of ore, concentrate and brine products, not lithium content; reporting changed about 1967 and Zimbabwe is missing 1966-67, so the early series jumps; lithium content and carbonate equivalent only from 2000"),
 "Magnesium Metal": ("smelter", "primary magnesium"), "Manganese": ("mine", "manganese content; before 1951 calculated as 45 % of gross weight"), "Nickel": ("mine", "recoverable nickel in ore; Soviet output included from 1953"),
 "Niobium (Columbium)": ("mine", "niobium content"), "Platinum-Group Metals": ("mine", "all platinum-group metals together"), "Rare Earths": ("mine", "rare-earth-oxide equivalent"),
 "Rhenium": ("mine", "rhenium content; 1985-97 mis-estimated for several major countries"), "Silicon": ("plant", "silicon content of ferrosilicon and silicon metal; Chinese silicon metal left out in 1964-2001 and some later years"),
 "Tantalum": ("mine", "tantalum content"), "Tellurium": ("refinery", "refined tellurium in reporting countries only; major producers such as the former Soviet Union and the US left out"), "Tin": ("mine", "tin content"),
 "Titanium Mineral Concentrates": ("mine", "gross weight; ilmenite used to make slag is not counted twice"), "Titanium Rutile": ("mine", "natural rutile, gross weight"), "Tungsten": ("mine", "tungsten content of concentrate"),
 "Vanadium": ("mine", "vanadium content; US left out 1927-31 and 1997-99; some years interpolated"), "Zirconium": ("mine", "zirconium mineral concentrates, gross weight; US left out 1944-52, 1959-87 and from 1993"),
 "Aluminum": ("smelter", "primary aluminium"), "Bauxite": ("mine", "dried bauxite; US left out from 1989"), "Alumina": ("refinery", "alumina; calcined equivalent after 1971"),
 "Boron": ("mine", "gross weight, except 1964-75 which is boric-oxide content: do not compare across those years"), "Cadmium": ("refinery", "refined cadmium; before 1932 selected countries only"), "Copper": ("mine", "copper content of mine output"),
 "Gold": ("mine", "gold content"), "Helium": ("plant", "US output plus the estimated CAPACITY of other countries, not actual world output; before 1963 US only"), "Iron Ore": ("mine", "gross weight; 1913-22 principal countries only; China adjusted to usable ore from 2010"),
 "Lead": ("mine", "SMELTER output for 1900-54 and MINE output from 1955: a break in the series"), "Mercury": ("mine", "US left out from 1993"), "Molybdenum": ("mine", "molybdenum content"), "Phosphate Rock": ("mine", "marketable phosphate rock, gross weight"),
 "Potash": ("mine", "K2O equivalent"), "Selenium": ("refinery", "refined selenium; US left out 1985-87 and from 1997; several producers not reported"), "Silver": ("mine", "recoverable silver content"),
 "Strontium": ("mine", "celestite, may be gross weight although the sheet says strontium content"), "Thorium": ("mine", "thorium oxide content; world data only 1960-77"), "Zinc": ("mine", "SMELTER output for 1900-12, 1914-17 and 1929-42, MINE output in the other years: breaks in the series"),
 "Titanium Sponge Metal": (None, ""), "Titanium Scrap": (None, "")}
FN = {"2017-cesiu": "Cesium", "germanum": "Germanium", "graphite": "Graphite (Natural)", "magnesium-metal": "Magnesium Metal", "niobium": "Niobium (Columbium)", "platinum": "Platinum-Group Metals", "rare-earths": "Rare Earths",
      "titanium-minerals": "Titanium Mineral Concentrates", "titanium-metal": "Titanium Sponge Metal", "phosphate": "Phosphate Rock", "iron_ore": "Iron Ore", "bauxite-alumina": "Bauxite"}
SHEETS = {"Alumina": "Alumina", "Natural & Synthetic Rutile": "Titanium Rutile", "Titanium scrap": "Titanium Scrap", "World plant production": None}
SKIP = {"Primary production", "Consumption", "Sheet1"}
sp = lambda x: re.sub(r"\s+", " ", str(x)).strip() if x is not None else ""


def kind(x):
    if isinstance(x, bool): return None
    if isinstance(x, (int, float)): return ("number", float("%.10g" % x), None)
    t = sp(x).replace(",", "")
    if t in ("", "`"): return None
    if re.fullmatch(r"\d+(\.\d+)?", t): return ("number", float(t), None)
    if t in ("--", "-", "—"): return ("none", 0.0, t)
    if t.upper() in ("W",): return ("withheld", None, "W")
    if t.upper() in ("NA",): return ("not available", None, "NA")
    if t.upper() == "XX": return ("not applicable", None, "XX")
    return ("text", None, sp(x)[:80])


def ds140():
    out, st = [], collections.Counter()
    for f in sorted(glob.glob(A + "*.xls*") + glob.glob(B + "ds140/*.xlsx")):
        base = os.path.basename(f)[6:-5]; wb = openpyxl.load_workbook(f, data_only=True)
        key = re.sub(r"-\d{4}(_\d)?$", "", base); com0 = FN.get(key, key.capitalize())
        for n, s in enumerate(wb.worksheets):
            if s.title in SKIP: continue
            R = [list(r) for r in s.iter_rows(values_only=True)]; h = next(i for i, r in enumerate(R) if sp(r[0]).lower() == "year")
            com = (SHEETS[s.title] or com0) if s.title in SHEETS else com0
            pre = " ".join(sp(x) for r in R[:h] for x in r if x); unit = re.search(r"metric tons \(t\) ?(.*?) unless", pre); unit = unit.group(1) if unit else ""
            mod = re.search(r"Last modification: ([A-Za-z]+ \d+, \d{4})", pre); H = [sp(x) for x in R[h]]
            two = R[h + 1] if h + 1 < len(R) and not sp(R[h + 1][0]) and any(sp(x) for x in R[h + 1]) else None
            if two:
                last = ""
                for j in range(1, len(H)): last = H[j] or last; H[j] = f"{last}: {sp(two[j])}" if sp(two[j]) else H[j]
            seen = set()
            for r in R[h + 1:]:
                y = sp(r[0])[:4]
                if not re.fullmatch(r"(19|20)\d\d", y): continue
                if y in seen: st[f"second {y} row left out ({com})"] += 1; continue
                seen.add(y)
                for j, name in enumerate(H):
                    if j == 0 or not name or re.match(r"unit value", name, re.I): continue
                    k = kind(r[j])
                    if k is None: continue
                    world = name.lower().startswith("world"); stage = None; note = None
                    if world:
                        stage, note = W[com]
                        if "refinery" in name.lower(): stage = "refinery"
                        if "plant" in name.lower(): stage, note = "plant", "nickel plant output"
                    u = unit or "gross weight"
                    if world and com == "Lithium": u = re.search(r"\((.*)\)", name).group(1)
                    if world and com == "Boron": u = "B2O3 content" if 1964 <= int(y) <= 1975 else "gross weight"
                    if world and com in ("Lead", "Zinc"):
                        yy = int(y); sm = yy <= 1954 if com == "Lead" else (yy <= 1912 or 1914 <= yy <= 1917 or 1929 <= yy <= 1942)
                        stage = "smelter" if sm else "mine"
                    if world and com == "Titanium Mineral Concentrates" and y == "1951" and "Slag" not in name: note += "; the 1951 figure looks like a misprint in the source (about one ninth of the years either side)"
                    out.append([com, "World" if world else "United States", name[:120], stage, u[:80], int(y), k[1], k[0], k[2], note, os.path.basename(f), mod.group(1) if mod else None])
    return out, st


def clean(x): return re.sub(r"(?<=[A-Za-z\).])\s*[\d,]+$", "", sp(x)).strip(" :")


def ds896():
    out = []
    SH = {("aluminum", "Alumina"): ("Alumina", "refinery"), ("aluminum", "Bauxite"): ("Bauxite", "mine"), ("aluminum", "Aluminum, primary production"): ("Aluminum", "smelter"), ("cadmium", "Refinery"): ("Cadmium", "refinery"),
          ("copper", "Mine"): ("Copper", "mine"), ("copper", "Refinery"): ("Copper", "refinery"), ("lead", "Mine"): ("Lead", "mine"), ("lead", "Refinery"): ("Lead", "refinery")}
    for f in sorted(glob.glob(B + "ds896/*.xlsx")):
        for s in openpyxl.load_workbook(f, data_only=True).worksheets:
            com, stage = SH[(os.path.basename(f)[6:-5], s.title.strip())]; R = [list(r) for r in s.iter_rows(values_only=True)]
            h = next(i for i, r in enumerate(R) if sp(r[0]).lower() == "country"); Y = {j: int(sp(x)[:4]) for j, x in enumerate(R[h]) if re.match(r"(19|20)\d\d", sp(x))}; j0 = min(Y)
            for r in R[h + 1:]:
                c = clean(r[0])
                if not c or re.match(r"^\d|^NA|^XX|^W |^Source|^--|^e", sp(r[0])) or not any(kind(r[j]) for j in Y): continue
                det = clean(r[1]) if j0 > 1 else {"mine": "Mine: Total", "refinery": "Refinery: Total", "smelter": "Smelter: Total"}[stage]
                for j, y in Y.items():
                    k = kind(r[j])
                    if k and k[0] != "not applicable": out.append([com, stage, det or "Total", bool(re.search(r"total$", det, re.I)) and not re.search(r"primary|secondary|undiff", det, re.I), c, y, k[1], "metric tons", k[1], k[0], k[2], None, "DS 896 (2015)", os.path.basename(f)])
    return out


MC = {"Barite": "Barite", "Graphite": "Graphite (Natural)", "Niobium": "Niobium (Columbium)", "Phosphate rock": "Phosphate Rock", "Rare earths": "Rare Earths", "Magnesium metal": "Magnesium Metal", "Gemanium": "Germanium", "Titanium & titanium dioxide": "Titanium Sponge Metal", "Zirconium and Hafnium": "Zirconium"}


def mcs25():
    R = list(csv.DictReader(io.StringIO(zipfile.ZipFile(Z).read("MCS2025_World_Data.csv").decode("utf-8-sig", errors="replace")))); out = []; st = collections.Counter()
    for r in R:
        r = {k.strip(): sp(v) for k, v in r.items() if k}; com, t, u = MC.get(r["COMMODITY"], r["COMMODITY"]), r["TYPE"], r["UNIT_MEAS"]; tl = t.lower()
        if "capacity" in tl: st["capacity rows left out"] += 1; continue
        if com == "Bauxite" and "alumina" in tl: com = "Alumina"
        if com == "Platinum-Group metals": com = "Palladium" if "palladium" in tl else "Platinum"
        if com == "Titanium Mineral Concentrates": com += ": Rutile" if "rutile" in tl else ": Ilmenite"
        if com.startswith("Titanium Mineral Concentrates") and r["COUNTRY"].lower().startswith("world"):  # the world lines name the mineral in the country column
            w = r["COUNTRY"].lower(); com = "Titanium Mineral Concentrates" + (": all" if "ilmenite and rutile" in w else ": Rutile" if "rutile" in w else ": Ilmenite")
        if com == "Silicon": com = "Silicon metal" if "metal" in tl else "Ferrosilicon"
        if com == "Iron Ore": com = "Iron Ore (iron content)" if "iron content" in tl else "Iron Ore"
        stage = "smelter" if "smelter" in tl else "refinery" if "refinery" in tl or tl.startswith("primary") else "mine" if tl.startswith(("mine", "boron", "soda ash, natural")) else "plant"
        if not u and com.startswith("Titanium Min"): u = "metric tons"
        if com.startswith("Titanium Min"): u = "thousand metric tons"; st["titanium rows: unit corrected to thousand tonnes"] += 1
        F = {"metric tons": 1, "thousand metric tons": 1e3, "thousand metric dry tons": 1e3, "million metric tons": 1e6, "kilograms": 1e-3}.get(u)
        for col, y in (("PROD_2023", 2023), ("PROD_EST_ 2024", 2024)):
            k = kind(r[col]); note = r["PROD_NOTES"]
            if k is None and re.search(r"^W for", note): k = ("withheld", None, "W")
            if k is None: st["blank production cells left out"] += 1; continue
            out.append([com, stage, t[:150], True, clean(r["COUNTRY"]), y, k[1], u, k[1] * F if k[1] is not None and F else None, k[0], k[2], note[:200] or ("USGS estimate" if y == 2024 else None), "MCS 2025", "MCS2025_World_Data.csv"])
    return out, st


g, c = connect(); g.rollback()
if "--undo" in sys.argv:
    c.execute("DROP VIEW IF EXISTS markets.production_by_country; DROP TABLE IF EXISTS markets.usgs_production_by_country, markets.usgs_historical_statistics"); c.execute("DELETE FROM core.data_sources WHERE created_by=%s", (TAG,)); g.commit(); print("UNDONE"); sys.exit()
if "--load" not in sys.argv: g.set_session(readonly=True)
H, st = ds140(); D = ds896(); M, st2 = mcs25(); P = D + M

c.execute("SELECT alias_lower, iso3 FROM core.country_aliases"); AL = dict(c.fetchall())
GONE = {"U.S.S.R.": "SUN", "Czechoslovakia": "CSK", "Yugoslavia": "YUG", "Serbia and Montenegro": "SCG", "South Africa, Republic of": "ZAF"}


def place(n):
    if re.match(r"world", n, re.I): return "World", None, "world"
    if re.match(r"other countr", n, re.I): return n, None, "other"
    b = re.sub(r"\s*\(.*\)$", "", n) if n.lower() not in AL else n
    if n.startswith("Germany:"): return n, None, "part"
    i = GONE.get(b) or AL.get(b.lower()); assert i, n
    return n, i, "former" if i in ("SUN", "CSK", "YUG", "SCG") else "country"


P = [r[:4] + list(place(r[4])) + r[5:] for r in P]
# commodity names and stages of the MCS 2026 rows, so the editions line up
V26 = """SELECT CASE WHEN commodity = 'Titanium Mineral Concentrates' THEN commodity || CASE WHEN detail ILIKE '%%ilmenite and rutile%%' THEN ': all' WHEN detail ILIKE '%%rutile%%' THEN ': Rutile' ELSE ': Ilmenite' END
         WHEN commodity = 'Silicon' THEN CASE WHEN detail ILIKE '%%metal%%' THEN 'Silicon metal' ELSE 'Ferrosilicon' END ELSE commodity END AS commodity,
    CASE WHEN commodity IN ('Silicon', 'Titanium Sponge Metal', 'Arsenic') THEN 'plant' WHEN detail ~* 'smelter' THEN 'smelter' WHEN detail ~* 'refinery|primary' THEN 'refinery' ELSE 'mine' END AS stage,
    detail::text, CASE WHEN country ILIKE 'World%%' THEN 'World' ELSE country END::text AS country, a.iso3::text AS iso3,
    CASE WHEN country ILIKE 'World%%' THEN 'world' WHEN country ILIKE 'Other%%' THEN 'other' ELSE 'country' END AS place_kind, data_year::int AS year, value_num::numeric AS value, unit::text AS unit,
    (value_num * CASE WHEN unit ILIKE 'thousand metric%%' THEN 1000 WHEN unit = 'kilograms' THEN 0.001 WHEN unit = 'metric tons' THEN 1 END)::numeric AS value_t,
    value_kind::text, notes::text AS note, 'MCS 2026'::text AS edition, 3 AS rank
  FROM markets.mcs_world_raw m LEFT JOIN core.country_aliases a ON a.alias_lower = lower(m.country) WHERE m.is_active AND m.statistic ILIKE 'prod%%' AND m.data_year >= 2024"""
c.execute(V26.replace("%%", "%")); N = c.fetchall(); k26 = {(r[0], r[1]) for r in N}; k25 = {(r[0], r[1]) for r in P if r[14] == "MCS 2025"}
print("DS 140 rows", len(H), dict(collections.Counter(r[7] for r in H)), "| world", sum(r[1] == "World" for r in H), "| commodities", len({r[0] for r in H}), "| years", min(r[5] for r in H), max(r[5] for r in H)); print("left out", dict(st))
print("by country rows", len(P), dict(collections.Counter((r[14], r[11]) for r in P)), "| commodities", {e: len({r[0] for r in P if r[14] == e}) for e in ("DS 896 (2015)", "MCS 2025")}); print("left out", dict(st2))
assert all(len(r) == 16 for r in P)
print("in 2026 edition but no 2023 match:", sorted(k26 - k25)); print("only in 2025 edition:", len(k25 - k26))
if "--load" not in sys.argv: print("DRY RUN: nothing written"); g.close(); sys.exit()
g.rollback(); g.set_session(readonly=False)
c.execute("""CREATE TABLE markets.usgs_historical_statistics (id serial PRIMARY KEY, commodity text NOT NULL, area text NOT NULL, statistic text NOT NULL, stage text, basis text, year int NOT NULL, value numeric, value_kind text NOT NULL, value_text text,
   note text, source_file text, last_modified text, source_system text DEFAULT 'USGS_DS140', created_by text DEFAULT %s, created_date timestamptz DEFAULT now(), UNIQUE (commodity, area, statistic, year))""", (TAG,))
c.execute("""CREATE TABLE markets.usgs_production_by_country (id serial PRIMARY KEY, commodity text NOT NULL, stage text NOT NULL, detail text, is_total boolean, country text, iso3 text, place_kind text, year int NOT NULL, value numeric, unit text, value_t numeric,
   value_kind text NOT NULL, value_text text, note text, edition text, source_file text, created_by text DEFAULT %s, created_date timestamptz DEFAULT now())""", (TAG,))
from psycopg2.extras import execute_values
execute_values(c, "INSERT INTO markets.usgs_historical_statistics (commodity, area, statistic, stage, basis, year, value, value_kind, value_text, note, source_file, last_modified) VALUES %s", H, page_size=2000)
execute_values(c, "INSERT INTO markets.usgs_production_by_country (commodity, stage, detail, is_total, country, iso3, place_kind, year, value, unit, value_t, value_kind, value_text, note, edition, source_file) VALUES %s",
               P, page_size=2000)
c.execute("CREATE INDEX ON markets.usgs_production_by_country (commodity, year)")
c.execute(f"""CREATE VIEW markets.production_by_country AS WITH u AS (
   SELECT commodity, stage, detail, country, iso3, place_kind, year, value, unit, value_t, value_kind, note, edition, CASE WHEN edition LIKE 'MCS%' THEN 2 ELSE 1 END AS rank FROM markets.usgs_production_by_country WHERE is_total UNION ALL {V26.replace("%%", "%")}),
   m AS (SELECT commodity, stage, year, max(rank) AS best FROM u GROUP BY 1, 2, 3)
   SELECT u.commodity, u.stage, u.detail, u.country, u.iso3, u.place_kind, u.year, u.value, u.unit, u.value_t, u.value_kind, u.note, u.edition FROM u JOIN m USING (commodity, stage, year) WHERE u.rank = m.best""")
for s, d, x, cav in (("USGS_DS140_STATS", "Historical Statistics for Mineral and Material Commodities in the United States (Data Series 140): world production and US production, trade, stocks and consumption", "https://www.usgs.gov/centers/national-minerals-information-center/historical-statistics-mineral-and-material-commodities",
                     "What the world series counts differs by mineral (note column); several leave out US output; some switch between smelter and mine output"),
                  ("USGS_DS896", "Historical global statistics for mineral and material commodities (Data Series 896): aluminium, bauxite, alumina, cadmium, copper, lead by country, 1990-2011/12", "https://www.usgs.gov/centers/nmic/historical-global-statistics-mineral-and-material-commodities", "2015 version; not revised since"),
                  ("USGS_MCS_2025_WORLD", "Mineral Commodity Summaries 2025 data release: world production by country, 2023 and 2024", "https://doi.org/10.5066/P13XCP3R", "2024 is an estimate, replaced by the 2026 edition where that has the mineral; editions revise earlier years")):
    c.execute("INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required, attribution_text, is_loaded, licence_status, caveats, evidence_location, evidence_date, is_active, created_by, created_date) VALUES (%s,'U.S. Geological Survey',%s,'US public domain (USGS-authored)',%s,false,%s,true,'Cleared: USGS-authored',%s,%s,now(),true,%s,now())",
              (s, d, x, "U.S. Geological Survey", cav, B, TAG))
c.execute("GRANT SELECT ON markets.usgs_historical_statistics, markets.usgs_production_by_country, markets.production_by_country TO cm_app_readonly")
g.commit(); print("LOADED")
