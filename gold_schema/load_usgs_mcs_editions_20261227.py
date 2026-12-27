"""Older USGS Mineral Commodity Summaries world tables (production by country) into markets.usgs_production_by_country, one edition per run.
 --edition 2022 | 2023 | 2024 [--dry | --load | --undo]     2022 edition: data years 2020 and 2021 (one CSV per mineral in D:/CriticalMineralsDB/USA/world.zip, CC0 / public domain, doi 10.5066/P9KKMCP4)
 2023 edition: 2021 and 2022 (world23.zip, doi 10.5066/P9WCYUI6);  2024 edition ver. 2.0: 2022 and 2023 (world24.zip, doi 10.5066/P144BA54)
 The view markets.production_by_country is rebuilt so that the newest edition wins for each mineral, stage and year. W / NA / '<1' stay without a value."""
import sys, re, csv, io, zipfile, collections
from load_gbase_grids_20261222 import connect
ED = {"2022": ("D:/CriticalMineralsDB/USA/world.zip", "https://doi.org/10.5066/P9KKMCP4"), "2023": ("D:/CriticalMineralsDB/USA/world23.zip", "https://doi.org/10.5066/P9WCYUI6"),
      "2024": ("D:/CriticalMineralsDB/USA/world24.zip", "https://doi.org/10.5066/P144BA54")}
e = sys.argv[sys.argv.index("--edition") + 1]; ZIP, DOI = ED[e]; TAG = f"usgs_mcs{e}_world_20261227"; EDN = f"MCS {e}"
C = {"alumi": ("Aluminum", "smelter"), "antim": ("Antimony", "mine"), "arsen": ("Arsenic", "plant"), "asbes": ("Asbestos", "mine"), "barit": ("Barite", "mine"), "bauxi": ("Bauxite", "mine"), "beryl": ("Beryllium", "mine"), "bismu": ("Bismuth", "refinery"),
     "boron": ("Boron", "mine"), "bromi": ("Bromine", "plant"), "cadmi": ("Cadmium", "refinery"), "cemen": ("Cement", "plant"), "chrom": ("Chromium", "mine"), "clays": ("Clays", "mine"), "cobal": ("Cobalt", "mine"), "coppe": ("Copper", "mine"),
     "diamo": ("Diamond (industrial)", "mine"), "diato": ("Diatomite", "mine"), "felds": ("Feldspar", "mine"), "feore": ("Iron Ore", "mine"), "fepig": ("Iron oxide pigments", "mine"), "feste": ("Iron and Steel", "plant"), "fluor": ("Fluorspar", "mine"),
     "galli": ("Gallium", "refinery"), "garne": ("Garnet (industrial)", "mine"), "gemst": ("Gemstones", "mine"), "germa": ("Germanium", "refinery"), "gold": ("Gold", "mine"), "graph": ("Graphite (Natural)", "mine"), "gypsu": ("Gypsum", "mine"),
     "heliu": ("Helium", "plant"), "indiu": ("Indium", "refinery"), "iodin": ("Iodine", "mine"), "kyani": ("Kyanite and Related Minerals", "mine"), "lead": ("Lead", "mine"), "lime": ("Lime", "plant"), "lithi": ("Lithium", "mine"), "manga": ("Manganese", "mine"),
     "mercu": ("Mercury", "mine"), "mgcomp": ("Magnesium Compounds", "mine"), "mgmet": ("Magnesium Metal", "smelter"), "mica": ("Mica (Natural)", "mine"), "molyb": ("Molybdenum", "mine"), "nicke": ("Nickel", "mine"), "niobi": ("Niobium (Columbium)", "mine"),
     "nitro": ("Nitrogen(fixed) - Ammonia", "plant"), "peat": ("Peat", "mine"), "perli": ("Perlite", "mine"), "phosp": ("Phosphate Rock", "mine"), "plati": ("Platinum", "mine"), "potas": ("Potash", "mine"), "pumic": ("Pumice & Pumicite", "mine"), "raree": ("Rare Earths", "mine"),
     "rheni": ("Rhenium", "mine"), "salt": ("Salt", "mine"), "sandi": ("Sand and gravel (industrial)", "mine"), "selen": ("Selenium", "refinery"), "silve": ("Silver", "mine"), "simet": ("Silicon: ferrosilicon and silicon metal", "plant"), "sodaa": ("Soda ash", "mine"),
     "stron": ("Strontium", "mine"), "sulfu": ("Sulfur", "plant"), "tanta": ("Tantalum", "mine"), "tellu": ("Tellurium", "refinery"), "timin": ("Titanium Mineral Concentrates: Ilmenite", "mine"), "tin": ("Tin", "mine"), "titan": ("Titanium Sponge Metal", "plant"),
     "talc": ("Talc, crude", "mine"), "stond": ("Stone (dimension)", "mine"), "zirco-hafni": ("Zirconium", "mine"), "tungs": ("Tungsten", "mine"), "vanad": ("Vanadium", "mine"), "vermi": ("Vermiculite", "mine"), "wolla": ("Wollastonite", "mine"), "zeoli": ("Zeolites (natural)", "mine"), "zinc": ("Zinc", "mine"), "zirco": ("Zirconium", "mine")}
U = {"t": ("metric tons", 1), "kt": ("thousand metric tons", 1e3), "Mt": ("million metric tons", 1e6), "mmt": ("million metric tons", 1e6), "kg": ("kilograms", 1e-3), "mct": ("million carats", None), "kct": ("thousand carats", None), "mcm": ("million cubic meters", None)}
UX = {("2023", "chrom"): ("thousand metric tons", 1e3)}  # (edition, file): unit where the header is wrong
sp = lambda x: re.sub(r"\s+", " ", str(x or "")).strip()


def kind(t):
    v = t.replace(",", "")
    if re.fullmatch(r"\d*\.?\d+", v): return "number", float(v), None
    if re.fullmatch(r"e\d*\.?\d+", v): return "number", float(v[1:]), t[:40]   # a stray footnote mark: e = estimated
    if v in ("—", "–", "-", "--"): return "none", 0.0, v
    if v.upper() == "W": return "withheld", None, "W"
    if v.upper() == "NA": return "not available", None, "NA"
    if re.match(r"<|less than", v, re.I): return "less_than_half_unit", None, t[:40]
    return None if v == "" else ("text", None, t[:80])


def read():
    z = zipfile.ZipFile(ZIP); out, st = [], collections.Counter()
    for n in z.namelist():
        m = re.search(r"mcs\d{4}-([\w-]+)_world\.csv$", n, re.I)
        if not m: continue
        b = z.read(n)
        try: t = b.decode("utf-8-sig")
        except UnicodeDecodeError: t = b.decode("mac_roman" if b"\xca" in b else "cp1252")
        R = [[sp(x) for x in r] for r in csv.reader(io.StringIO(t, newline="")) if any(sp(x) for x in r)]; h = R[0]; k = m.group(1)
        cols = [(i, re.match(r"Prod_(?:Sponge_)?([a-z]+)_+(Est_)?(20\d\d)$", x, re.I)) for i, x in enumerate(h) if re.match("prod(?!_?note)", x, re.I)]; assert all(q for _, q in cols), (n, h)
        if not cols: st[f"no production columns ({k})"] += len(R) - 1; continue
        ti = h.index("Type") if "Type" in h else h.index("Form") if "Form" in h else 2; ni = next((i for i, x in enumerate(h) if re.match("prod_?notes?$", x, re.I)), None); ci = h.index("Country")
        us_out = bool(re.search(r"World total exclude?s? U\.?S", "".join(z.read(x).decode("utf8", "replace") for x in z.namelist() if x.lower().endswith("_meta.xml") and f"-{k[:5]}" in x.lower()), re.I))
        for r in R[1:]:
            typ, ctry = r[ti], r[ci]; tl = typ.lower(); com, stage = C[k]; note = [r[ni][:200]] if ni is not None and r[ni] else []
            if "capacity" in tl and "sponge metal production" not in tl: st["capacity rows left out"] += 1; continue
            if k == "bauxi" and "alumina" in tl: com, stage = "Alumina", "refinery"
            if k in ("coppe", "lead") and "refinery" in tl: stage = "refinery"
            if k == "plati" and "palladium" in tl: com = "Palladium"
            if k == "feore" and "iron content" in tl: com = "Iron Ore (iron content)"
            if k == "timin": com = "Titanium Mineral Concentrates: " + ("all" if re.search("il\\w+ and rutile", tl) else "Rutile" if "rutile" in tl else "Ilmenite")
            if k == "simet" and "combined" not in tl: com = "Silicon metal" if "silicon metal" in tl else "Ferrosilicon"
            if k == "sodaa" and "synthetic" in tl: stage = "plant"
            if k in ("bismu", "tellu") and "mine" in tl: note.append("the file says 'mine production', but the figures are refinery output")
            if ctry.lower().startswith("world"):
                if us_out or "exclud" in tl: note.append("world total leaves out US production")
                if k == "sodaa": pass
            for i, q in cols:
                kd = kind(r[i])
                if kd is None: st["blank cells left out"] += 1; continue
                u, f = UX.get((e, k)) or U.get(q.group(1)) or U[q.group(1).lower()]; y = int(q.group(3)); nn = note + (["USGS estimate"] if q.group(2) or (kd[2] or "").startswith("e") else [])
                out.append([com, stage, typ[:150] or None, True, ctry, y, kd[1], u, kd[1] * f if kd[1] is not None and f else None, kd[0], kd[2], "; ".join(nn) or None, EDN, n.split("/")[-1]])
    return out, st


g, c = connect(); g.rollback()

c.execute("SELECT pg_get_viewdef('markets.production_by_country'::regclass, true)"); VIEW = c.fetchone()[0]; g.rollback()
if "--undo" in sys.argv:
    c.execute("DELETE FROM markets.usgs_production_by_country WHERE created_by = %s", (TAG,)); n = c.rowcount; c.execute("DELETE FROM core.data_sources WHERE created_by = %s", (TAG,)); g.commit(); print("UNDONE", n); sys.exit()
if "--load" not in sys.argv: g.set_session(readonly=True)
c.execute("SELECT alias_lower, iso3 FROM core.country_aliases"); AL = dict(c.fetchall())


BAD = set()


def place(n):
    if re.match(r"world", n, re.I): return "World", None, "world"
    n = re.sub(r"(?<=\))\d+$", "", n)
    if n.lower() not in AL and n.endswith("e") and n[:-1].lower() in AL: n = n[:-1]   # stray footnote mark
    if re.match(r"other( countr|$)", n, re.I): return n, None, "other"
    b = n if n.lower() in AL else re.sub(r"\s*\(.*\)$", "", n); b = re.sub(r"(?<=[a-z])\d+$", "", b); i = AL.get(b.lower()) or AL.get(b.split(",")[0].lower())
    if not i: BAD.add(n)
    return (b if re.search(r"significant|rounded", n) else n), i, "country"


R, st = read(); R = [r[:4] + list(place(r[4])) + r[5:] for r in R]; print("names without a country code:", BAD)
R = [r[:11] + (["not applicable"] if r[12] == "XX" else [r[11]]) + r[12:] for r in R]
c.execute("SELECT commodity, year, country, value, unit FROM markets.usgs_production_by_country WHERE edition = 'MCS 2025' AND commodity = 'Sand and gravel (industrial)' AND unit = 'metric tons'"); SAND = c.fetchall()
OLD = [("'MCS%'::text THEN 2", "'MCS%'::text THEN \"right\"(usgs_production_by_country.edition, 4)::integer"), ("3 AS rank", "2026 AS rank")]
print("rows", len(R), dict(collections.Counter(r[11] for r in R)), "| commodities", len({r[0] for r in R}), "| countries", len({r[5] for r in R if r[5]}), "| years", sorted({r[7] for r in R})); print("left out", dict(st))
print("industrial sand rows of the 2025 edition to relabel as thousand tonnes:", len(SAND)); print("view text found:", [a in VIEW or VIEW.count("AS rank") for a, _ in OLD])
if "--load" not in sys.argv: print("DRY RUN: nothing written"); g.close(); sys.exit()
g.rollback(); g.set_session(readonly=False)
from psycopg2.extras import execute_values
c.execute("SELECT count(*) FROM markets.usgs_production_by_country WHERE edition = %s", (EDN,)); assert c.fetchone()[0] == 0, "already loaded"
execute_values(c, "INSERT INTO markets.usgs_production_by_country (commodity, stage, detail, is_total, country, iso3, place_kind, year, value, unit, value_t, value_kind, value_text, note, edition, source_file, created_by) VALUES %s", [r + [TAG] for r in R], page_size=2000)
# corrections to the 2025 edition (repeatable): industrial sand is labelled metric tons but holds thousand tonnes; world kaolin 2024 is a misprint in the source
c.execute("""UPDATE markets.usgs_production_by_country SET unit = 'thousand metric tons', value_t = value * 1000, note = concat_ws('; ', note, 'the file says metric tons, but the values are thousand metric tons (corrected 27 Dec 2026)')
             WHERE edition = 'MCS 2025' AND commodity = 'Sand and gravel (industrial)' AND unit = 'metric tons'"""); print("sand rows corrected", c.rowcount)
c.execute("""UPDATE markets.usgs_production_by_country SET note = concat_ws('; ', note, 'probable misprint in the source: the countries listed add up to about ten times this world total')
             WHERE edition = 'MCS 2025' AND commodity = 'Clays' AND detail ILIKE '%kaolin%' AND place_kind = 'world' AND year = 2024 AND coalesce(note, '') NOT LIKE '%misprint%'"""); print("kaolin rows flagged", c.rowcount)
NEW = VIEW.replace(*OLD[0]).replace("3 AS rank", "2026 AS rank")
assert "2026 AS rank" in NEW and '"right"(' in NEW
c.execute("CREATE OR REPLACE VIEW markets.production_by_country AS " + NEW)
c.execute("INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required, attribution_text, is_loaded, licence_status, caveats, evidence_location, evidence_date, is_active, created_by, created_date) VALUES (%s,'U.S. Geological Survey',%s,'US public domain (USGS-authored)',%s,false,'U.S. Geological Survey',true,'Cleared: USGS-authored',%s,%s,now(),true,%s,now())",
          (f"USGS_MCS_{e}_WORLD", f"Mineral Commodity Summaries {e} data release: world production by country, {min(r[7] for r in R)} and {max(r[7] for r in R)}", DOI, "The later year is an estimate; later editions revise these figures", ZIP, TAG))
c.execute("SELECT count(*), count(DISTINCT commodity) FROM markets.production_by_country WHERE edition = %s", (EDN,)); print("in the view", c.fetchone())
g.commit(); print("LOADED")
