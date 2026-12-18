"""Load a regional geology map layer (surface geology units) and link core.occurrences to the unit each falls in (2026-12-17).

Sources (licences checked 17 Dec 2026, see memory water-geology-layers-20261201; downloaded 17 Dec on user OK ("Build it") into
D:/CriticalMineralsDB/Global/Geology):
- GA_SURFACE_GEOLOGY_1M   Geoscience Australia, Surface Geology of Australia 1:1 million scale dataset 2012 edition (Raymond et al. 2012,
                          eCat 74619, doi:10.26186/74619), CC BY 4.0. GeologicUnitPolygons1M.shp (GDA94).
- EGDI_SURFACE_GEOLOGY_1M EuroGeoSurveys EGDI 1:1 Million pan-European Surface Geology (doi:10.22008/y9hj-va55), CC BY 4.0; Malta part:
                          acknowledge the Continental Shelf Department. GeologicUnitView.gpkg (EPSG:3034, 21 Mar 2024). Units carry only
                          INSPIRE lithology / age terms (no names); the 'country' field is the contributing survey.
- USGS_SGMC               USGS State Geologic Map Compilation, conterminous US (Horton, San Juan and Stoeser 2017, DS 1052 v1.1,
                          doi:10.5066/F7WH2N65), CC0. SGMC_Geology polygons + Units / Age / Lithology tables.
- USGS_AK_SIM3340         USGS Geologic Map of Alaska (Wilson, Hults, Mull and Karl 2015, SIM 3340, doi:10.3133/sim3340), public domain.
                          AKStategeol_poly (detailed) + nsaunits (source-map unit descriptions) + nsaage / nsalith (state-unit ages, lithology).
- GSC_CANADA_5M           Geological Survey of Canada, Geological Map of Canada 1:5 000 000 (Wheeler et al. 1996, Map 1860A,
                          doi:10.4095/208175), Open Government Licence - Canada (open.canada.ca record 4c9f59d6-667f-8285-a75d-25ac73d61e9b;
                          licence checked + loaded 18 Dec 2026 on user OK "Load Canada"). Roxcan polygons (EPSG:3978); no unit names, so the
                          name is built from age + rock type + geological province; offshore polygons skipped. Coarse: only fills occurrences no finer map covers.

Tables (new):
- core.geology_map_units     one row per map unit: source_system, unit_key, region, source_area (state / contributing survey), unit_label,
                             unit_name, lithology_group (common classes), lithology, age_text, age_max_ma / age_min_ma (older / younger
                             bound, Ma), description, reference, scale_denominator.
- core.geology_map_polygons  polygon_id, unit_id, source_system, geom MultiPolygon 4326.
- core.occurrence_geology_map occurrence_id -> unit_id + polygon_id (point in polygon; smallest polygon if overlapping).
Numeric ages for GA and EGDI come from ICS age names via geologic_timescale.py; SGMC and Alaska carry their own MIN_MA / MAX_MA.

Occurrences whose position_accuracy is REGIONAL or UNRELIABLE (country/province placeholders, see
fix_placeholder_positions_20261218.py) are never linked: their point is not the site.
Usage: python load_geology_map_20261217.py [--dry] [--only GA,EGDI,SGMC,AK,CA] | --link-only | --undo | --undo-source CA
With --only CA (a source added after the first full load) occurrences already linked keep their link; only unlinked ones are linked
to the new source (a full --link-only re-link would give the same answer, as the smallest polygon wins, but takes much longer).
"""
import io, os, re, sys, time, json
import pandas as pd
import psycopg2
import pyogrio
from shapely import make_valid, force_2d, wkb
from shapely.geometry import MultiPolygon, Polygon, GeometryCollection
from geologic_timescale import age_range, pretty

DRY = "--dry" in sys.argv
UNDO = "--undo" in sys.argv
LINK_ONLY = "--link-only" in sys.argv
ONLY = sys.argv[sys.argv.index("--only") + 1].split(",") if "--only" in sys.argv else ["GA", "EGDI", "SGMC", "AK", "CA"]
UNDO_SOURCE = sys.argv[sys.argv.index("--undo-source") + 1] if "--undo-source" in sys.argv else None
ADDED_LATER = {"CA"}  # loaded after the first full run: link only occurrences without a link
HERE = os.path.dirname(os.path.abspath(__file__))
TAG = "load_geology_map_20261217"
G = "D:/CriticalMineralsDB/Global/Geology/"
GA_SHP = G + "GA_Australia_1M/unz/shapefiles/GeologicUnitPolygons1M.shp"
EGDI_GPKG = G + "EGDI_Europe_1M/GeologicUnitView.gpkg"
SGMC_GDB = G + "USGS_SGMC/unz/USGS_SGMC_Geodatabase/USGS_StateGeologicMapCompilation_ver1.1.gdb"
AK_GDB = G + "USGS_Alaska_SIM3340/unz/sim3340_gdb/AKgeol_web_gdb/geologic_data/AKStategeol.gdb"
CA_GDB = G + "GSC_Canada_5M/unz/geological_map_canada_wheeler.gdb"
CHUNK = 40000

DDL = """
CREATE TABLE core.geology_map_units (
  unit_id            serial PRIMARY KEY,
  source_system      text NOT NULL,
  unit_key           text NOT NULL,
  region             text NOT NULL,
  source_area        text,
  unit_label         text,
  unit_name          text,
  lithology_group    text,
  lithology          text,
  age_text           text,
  age_max_ma         numeric,
  age_min_ma         numeric,
  description        text,
  reference          text,
  scale_denominator  integer,
  UNIQUE (source_system, unit_key)
);
CREATE TABLE core.geology_map_polygons (
  polygon_id     bigserial PRIMARY KEY,
  unit_id        integer NOT NULL REFERENCES core.geology_map_units(unit_id) ON DELETE CASCADE,
  source_system  text NOT NULL,
  geom           geometry(MultiPolygon, 4326) NOT NULL
);
CREATE TABLE core.occurrence_geology_map (
  occurrence_id  integer PRIMARY KEY REFERENCES core.occurrences(occurrence_id),
  unit_id        integer NOT NULL REFERENCES core.geology_map_units(unit_id) ON DELETE CASCADE,
  polygon_id     bigint NOT NULL
);
COMMENT ON TABLE core.geology_map_units IS 'Regional surface geology map units (1:1M-scale compilations): GA Australia (CC BY 4.0), EGDI Europe (CC BY 4.0), USGS SGMC conterminous US (CC0), USGS Alaska SIM 3340 (public domain). Map units, not deposit host rocks.';
COMMENT ON TABLE core.occurrence_geology_map IS 'Occurrence -> the map unit its point falls in (regional map, about 1:1M; a point near a contact may sit in the neighbouring unit).';
"""

SOURCES = {
    "GA": dict(ss="GA_SURFACE_GEOLOGY_1M", publisher="Geoscience Australia",
               name="Surface Geology of Australia 1:1 million scale dataset, 2012 edition (core.geology_map_units / core.geology_map_polygons, region Australia)",
               licence="CC BY 4.0", url="https://ecat.ga.gov.au/geonetwork/srv/api/records/c8856c41-0d5b-2b1d-e044-00144fdd4fa6",
               attrib="Surface geology: (c) Commonwealth of Australia (Geoscience Australia) 2012, Surface Geology of Australia 1:1M (Raymond et al. 2012, doi:10.26186/74619), CC BY 4.0; simplified attributes.",
               status="Cleared: CC BY 4.0 in GA eCat record 74619 (resource constraints)",
               ev=G + "GA_Australia_1M"),
    "EGDI": dict(ss="EGDI_SURFACE_GEOLOGY_1M", publisher="EuroGeoSurveys (EGDI; custodian GeoZS)",
                 name="EGDI 1:1 Million pan-European Surface Geology (core.geology_map_units / core.geology_map_polygons, region Europe)",
                 licence="CC BY 4.0", url="https://metadata.europe-geology.eu/record/full/5f7db57f-6e84-4484-835f-706b0a010833",
                 attrib="Surface geology: EGDI 1:1 Million pan-European Surface Geology, EuroGeoSurveys (doi:10.22008/y9hj-va55), CC BY 4.0; Malta data courtesy of the Continental Shelf Department; simplified attributes.",
                 status="Cleared: CC BY 4.0 in the EGDI pan-European metadata records (older per-country OneGeology services NOT used)",
                 ev=G + "EGDI_Europe_1M"),
    "SGMC": dict(ss="USGS_SGMC", publisher="U.S. Geological Survey",
                 name="State Geologic Map Compilation (SGMC) geodatabase of the conterminous United States v1.1 (core.geology_map_units / core.geology_map_polygons, region USA)",
                 licence="CC0 1.0 (public domain)", url="https://www.sciencebase.gov/catalog/item/5888bf4fe4b05ccb964bab9d",
                 attrib="Surface geology: Horton, San Juan and Stoeser (2017), USGS State Geologic Map Compilation, Data Series 1052 (doi:10.5066/F7WH2N65); not endorsed by USGS.",
                 status="Cleared: CC0 on the USGS data page; metadata access/use constraints none (describe changes, no endorsement)",
                 ev=G + "USGS_SGMC"),
    "AK": dict(ss="USGS_AK_SIM3340", publisher="U.S. Geological Survey",
               name="Geologic Map of Alaska, SIM 3340 (core.geology_map_units / core.geology_map_polygons, region Alaska)",
               licence="Public domain (USGS)", url="https://pubs.usgs.gov/sim/3340/",
               attrib="Surface geology: Wilson, Hults, Mull and Karl (2015), Geologic Map of Alaska, USGS SIM 3340 (doi:10.3133/sim3340); not endorsed by USGS.",
               status="Cleared: USGS public domain; metadata access/use constraints none",
               ev=G + "USGS_Alaska_SIM3340"),
    "CA": dict(ss="GSC_CANADA_5M", publisher="Natural Resources Canada (Geological Survey of Canada)",
               name="Geological Map of Canada 1:5 000 000, Map 1860A (core.geology_map_units / core.geology_map_polygons, region Canada)",
               licence="Open Government Licence - Canada", url="https://open.canada.ca/data/dataset/4c9f59d6-667f-8285-a75d-25ac73d61e9b",
               attrib="Surface geology: Contains information licensed under the Open Government Licence - Canada. Wheeler, J.O. et al. (1996), Geological Map of Canada, Geological Survey of Canada Map 1860A, scale 1:5 000 000 (doi:10.4095/208175); simplified attributes.",
               status="Cleared: Open Government Licence - Canada on the open.canada.ca record (checked 18 Dec 2026)",
               ev=G + "GSC_Canada_5M", date="2026-12-18",
               caveat="National map at 1:5 000 000 (1996): a deposit point is matched to a broad mapped unit (rock type and age across a belt), which is often not its host rock; used only where no finer map covers the point; lithology_group is a simplified class derived by this platform."),
}


# ---------- common lithology classes ----------
GROUPS = ["igneous intrusive", "igneous volcanic", "igneous (undivided)", "metamorphic", "sedimentary", "unconsolidated sediment",
          "mixed / other", "water or ice"]
_RULES = [  # checked in order on a lower-case term
    ("water or ice", r"^(water|ice|dam)$"),
    ("igneous volcanic", r"basalt|andesit|rhyol|dacit|trachy|tuff|pyroclast|volcan|basanit|lava|komatii|ash|ignimbr|phonolit|lapill|fine.?grained.?igneous|aphanit"),
    ("igneous intrusive", r"granit|granodior|tonalit|trondhjem|gabbr|diorit|monzon|syenit|pluton|intrusiv|ultramafic|ultrabasic|peridot|dunit|pyroxenit|phaneritic|pegmat|carbonatit|doleri|porphyr|anorthosit|norit|hypabyss|alkaline"),
    ("metamorphic", r"gneiss|schist|amphibolit|marble|quartzit|slate|phyllit|migmatit|granulit|eclogit|hornfels|metamorph|serpentin|skarn|mylonit|metasomat|tectonit|cataclas|metased|metaign|granoblast|fault.?related"),
    ("sedimentary", r"sandstone|mudstone|shale|limestone|dolomit|dolostone|conglomer|wacke|arenit|siltstone|claystone|chalk|carbonate|evaporit|iron.?formation|coal|chert|clastic.?sedimentary.?rock|sedimentary.?rock|^sedimentary|organic.?rich|marl|breccia|calcar|phosphor|banded"),
    ("unconsolidated sediment", r"sand|gravel|clay|silt|peat|diamict|till|alluvi|surficial|unconsolidated|sediment|mud|regolith|loess|colluv|anthropogenic|moraine|detrital"),
    ("igneous (undivided)", r"igneous"),
]


def lith_group(term):
    t = (term or "").lower().strip()
    if not t: return None
    for g_, rx in _RULES:
        if re.search(rx, t): return g_
    return "mixed / other"


def sgmc_group(gen):
    g_ = (gen or "").lower()
    if g_ in ("water", "ice", "dam"): return "water or ice"
    if " and " in g_ or g_.startswith(("melange", "tectonite")): return "mixed / other"
    if g_.startswith("igneous, intrusive"): return "igneous intrusive"
    if g_.startswith("igneous, volcanic"): return "igneous volcanic"
    if g_.startswith("igneous"): return "igneous (undivided)"
    if g_.startswith("metamorphic"): return "metamorphic"
    if g_.startswith("sedimentary"): return "sedimentary"
    if g_.startswith("unconsolidated"): return "unconsolidated sediment"
    return "mixed / other"


def ak_group(l1, l2):
    l1 = (l1 or "").lower(); l2 = (l2 or "").lower()
    if l1 == "igneous": return "igneous volcanic" if l2 == "volcanic" else ("igneous intrusive" if l2 in ("plutonic", "hypabyssal") else "igneous (undivided)")
    return {"metamorphic": "metamorphic", "sedimentary": "sedimentary", "unconsolidated": "unconsolidated sediment",
            "water": "water or ice", "tectonite": "mixed / other"}.get(l1, "mixed / other")


# ---------- helpers ----------
def clean(v):
    if v is None: return None
    try:
        if v != v: return None
    except Exception: pass
    s = re.sub(r"\s+", " ", str(v)).strip()
    if s.lower() in ("", "none", "nan", "unknown") or "VoidReasonValue" in s or "/nil/OGC/" in s: return None
    return s


def num(v):
    try:
        f = float(v)
        return None if f != f else f
    except Exception: return None


def to_multi(geom):
    if geom is None or geom.is_empty: return None
    geom = force_2d(geom)
    if not geom.is_valid: geom = make_valid(geom)
    if isinstance(geom, Polygon): return MultiPolygon([geom])
    if isinstance(geom, MultiPolygon): return geom
    if isinstance(geom, GeometryCollection):
        ps = []
        for p in geom.geoms:
            if isinstance(p, Polygon): ps.append(p)
            elif isinstance(p, MultiPolygon): ps.extend(p.geoms)
        return MultiPolygon(ps) if ps else None
    return None


def tsv(v):
    if v is None: return "\\N"
    return str(v).replace("\\", "\\\\").replace("\t", " ").replace("\n", " ").replace("\r", " ")


def chunks(path, layer, columns):
    n = pyogrio.read_info(path, layer=layer)["features"]
    for s in range(0, n, CHUNK):
        df = pyogrio.read_dataframe(path, layer=layer, columns=columns, skip_features=s, max_features=CHUNK)
        if df.crs is not None and df.crs.to_epsg() != 4326: df = df.to_crs(4326)
        yield df


# ---------- per-source unit attributes + polygon streams ----------
def ga_source():
    cols = ["MAPSYMBOL", "NAME", "DESCR", "TYPENAME", "GEOLHIST", "OLDAGE_URI", "YNGAGE_URI", "LITHOLOGY", "REPLTH_URI", "SOURCE", "GEOLUNITID", "FRAME"]
    units = {}

    def polys():
        for df in chunks(GA_SHP, None, cols):
            for r in df.itertuples(index=False):
                key = f"{clean(r.GEOLUNITID) or ''}|{clean(r.MAPSYMBOL) or ''}"
                if key not in units:
                    old = clean(r.OLDAGE_URI); yng = clean(r.YNGAGE_URI)
                    oa = age_range(old.rsplit("/", 1)[-1]) if old else None
                    ya = age_range(yng.rsplit("/", 1)[-1]) if yng else None
                    rep = clean(r.REPLTH_URI); rep = rep.rsplit("/", 1)[-1].replace("_", " ") if rep else None
                    lith = clean(r.LITHOLOGY)
                    units[key] = dict(region="Australia", source_area=None, unit_label=clean(r.MAPSYMBOL), unit_name=re.sub(r"\s+\d+$", "", clean(r.NAME) or "") or None,  # informal GA names end in an id
                                      lithology_group=lith_group(rep) if rep else lith_group(lith),
                                      lithology="; ".join(x for x in [rep, lith] if x) or None,
                                      age_text=clean(r.GEOLHIST) or " - ".join(pretty(x.rsplit("/", 1)[-1]) for x in [old, yng] if x) or None,
                                      age_max_ma=oa[0] if oa else (ya[0] if ya else None), age_min_ma=ya[1] if ya else (oa[1] if oa else None),
                                      description=clean(r.DESCR), reference=clean(r.SOURCE), scale_denominator=1000000)
                yield key, r.geometry
    return units, polys


def egdi_source():
    cols = ["country", "geolunitid", "name", "description", "representativeage_title", "representativelithology_title",
            "representativeolderage_uri_title", "representativeyoungerage_uri_title", "numericolderage", "numericyoungerage", "geologicunittype_title"]
    units = {}; seen = {}

    def polys():
        for df in chunks(EGDI_GPKG, "GeologicUnitView", cols):
            for r in df.itertuples(index=False):
                age = clean(r.representativeage_title); lith = clean(r.representativelithology_title)
                nm0 = clean(r.name); ds0 = clean(r.description)
                old = clean(r.representativeolderage_uri_title); yng = clean(r.representativeyoungerage_uri_title)
                key = f"{r.country}|{age or ''}|{lith or ''}|{old or ''}|{yng or ''}"  # survey + lithology + age (EGDI ids are per polygon)
                if key not in units:
                    oa = age_range(old) if old else None; ya = age_range(yng) if yng else None; ra = age_range(age) if age else None
                    amax = num(r.numericolderage) or (oa[0] if oa else (ra[0] if ra else None))
                    amin = num(r.numericyoungerage) if num(r.numericyoungerage) is not None else (ya[1] if ya else (ra[1] if ra else None))
                    nm = clean(r.name)
                    if nm and (re.fullmatch(r"[\w.\-]*\d[\w.\-]*", nm) or nm.startswith("{")): nm = None  # ids, not names
                    desc = clean(r.description)
                    if desc and (desc.startswith("{") or re.fullmatch(r"[A-Za-z_]*[\d_.\-]*[A-Za-z_\d]*", desc) and not re.search(r"\s", desc)): desc = None
                    agetxt = " - ".join(pretty(x) for x in [old, yng] if x) if (old or yng) else pretty(age)
                    units[key] = dict(region="Europe", source_area=clean(r.country), unit_label=None, unit_name=nm,
                                      lithology_group=lith_group(lith), lithology=pretty(lith), age_text=agetxt,
                                      age_max_ma=amax, age_min_ma=amin, description=desc, reference=None, scale_denominator=1000000)
                seen.setdefault(key, [set(), set()]); seen[key][0].add(nm0); seen[key][1].add(ds0)
                yield key, r.geometry
        for key, (ns, ds) in seen.items():  # a grouped unit keeps a name / description only if all its polygons agree
            if len(ns) > 1: units[key]["unit_name"] = None
            if len(ds) > 1: units[key]["description"] = None
    return units, polys


def sgmc_source():
    u = pyogrio.read_dataframe(SGMC_GDB, layer="Units", read_geometry=False)
    a = pyogrio.read_dataframe(SGMC_GDB, layer="Age", read_geometry=False).drop_duplicates("UNIT_LINK").set_index("UNIT_LINK")
    u = u.drop_duplicates("UNIT_LINK").set_index("UNIT_LINK")
    cols = ["STATE", "SGMC_LABEL", "UNIT_LINK", "UNIT_NAME", "MAJOR1", "MAJOR2", "MAJOR3", "MINOR1", "MINOR2", "GENERALIZED_LITH", "REFERENCE", "AGE_MIN", "AGE_MAX"]
    units = {}

    def polys():
        for df in chunks(SGMC_GDB, "SGMC_Geology", cols):
            for r in df.itertuples(index=False):
                key = clean(r.UNIT_LINK) or f"{r.STATE}|{r.SGMC_LABEL}"
                if key not in units:
                    ur = u.loc[key] if key in u.index else None
                    ar = a.loc[key] if key in a.index else None
                    majors = [clean(x) for x in (r.MAJOR1, r.MAJOR2, r.MAJOR3) if clean(x)]
                    minors = [clean(x) for x in (r.MINOR1, r.MINOR2) if clean(x)]
                    lith = "; ".join(majors) + (f" (minor: {', '.join(minors)})" if minors else "") if majors else None
                    units[key] = dict(region="USA", source_area=clean(r.STATE), unit_label=clean(r.SGMC_LABEL), unit_name=clean(r.UNIT_NAME),
                                      lithology_group=sgmc_group(clean(r.GENERALIZED_LITH)),
                                      lithology=", ".join(x for x in [clean(r.GENERALIZED_LITH), lith] if x) or None,
                                      age_text=clean(ur["UNIT_AGE"]) if ur is not None else None,
                                      age_max_ma=num(ar["MAX_MA"]) if ar is not None else None, age_min_ma=num(ar["MIN_MA"]) if ar is not None else None,
                                      description=clean(ur["UNITDESC"]) if ur is not None else None, reference=clean(r.REFERENCE), scale_denominator=None)
                yield key, r.geometry
    return units, polys


def ak_source():
    nu = pyogrio.read_dataframe(AK_GDB, layer="nsaunits", read_geometry=False).drop_duplicates("SOURCE_CLASS").set_index("SOURCE_CLASS")
    na = pyogrio.read_dataframe(AK_GDB, layer="nsaage", read_geometry=False).drop_duplicates("NSACLASS").set_index("NSACLASS")
    nl = pyogrio.read_dataframe(AK_GDB, layer="nsalith", read_geometry=False)
    nl = nl[nl.RANK.fillna("").str.contains("major", case=False)]
    lith_by = {}
    for k, d in nl.groupby("NSACLASS"):
        terms = [clean(x) for x in d.LOWEST if clean(x)]
        first = d.iloc[0]
        lith_by[k] = (ak_group(first.LITH1, first.LITH2), ", ".join(dict.fromkeys(terms)) or None)
    cols = ["SOURCECLASS", "NSACLASS", "STATE_LABEL", "STATE_UNITNAME", "AGE_RANGE", "SOURCE"]
    units = {}

    def polys():
        for df in chunks(AK_GDB, "AKStategeol_poly", cols):
            for r in df.itertuples(index=False):
                key = clean(r.SOURCECLASS) or f"{r.STATE_LABEL}|{r.NSACLASS}"
                if key not in units:
                    q = nu.loc[key] if key in nu.index else None
                    nsa = int(r.NSACLASS) if num(r.NSACLASS) is not None else None
                    ag = na.loc[nsa] if nsa in na.index else None
                    lg, lt = lith_by.get(nsa, (None, None))
                    if lg is None and q is not None: lg = lith_group(clean(q["ROCK_CLASS"]))
                    qn = clean(q["UNIT_NAME"]) if q is not None else None
                    units[key] = dict(region="Alaska", source_area=clean(r.SOURCE), unit_label=clean(r.STATE_LABEL),
                                      unit_name=clean(r.STATE_UNITNAME) + (f" (source map unit: {qn})" if qn and qn.lower() not in clean(r.STATE_UNITNAME).lower() else "") if clean(r.STATE_UNITNAME) else qn,
                                      lithology_group=lg, lithology=lt, age_text=clean(r.AGE_RANGE) or (clean(q["AGE"]) if q is not None else None),
                                      age_max_ma=num(ag["MAX_MA"]) if ag is not None else None, age_min_ma=num(ag["MIN_MA"]) if ag is not None else None,
                                      description=clean(q["DESCRIPTION"]) if q is not None else None, reference=None, scale_denominator=None)
                yield key, r.geometry
    return units, polys


def ca_age(*names):
    """GSC age text like 'undivided Mesoarchean-Neoarchean', 'middle Paleoproterozoic', 'lower Cretaceous' -> (max, min) Ma."""
    for nm in names:
        t = clean(nm)
        if not t: continue
        t = re.sub(r"^undivided\s+", "", t)
        parts = [x.strip() for x in t.split("-") if x.strip()]
        rs = []
        for i, part in enumerate(parts):
            r = age_range(part) or age_range(re.sub(r"^(lower|middle|upper|early|late)\s+", "", part))
            rs.append(r)
        if rs and all(rs): return rs[0][0], rs[-1][1]
    return None


CA_GROUP = {"sedimentary rocks": "sedimentary", "intrusive rocks": "igneous intrusive", "volcanic rocks": "igneous volcanic",
            "metamorphic rocks": "metamorphic", "sedimentary and volcanic rocks": "mixed / other"}


def ca_source():
    cols = ["UNIT", "DOMAIN", "COUNTRY", "ERA", "PERIOD", "EPOCH", "REWORKAG", "RXTP", "SUBRXTP", "AGERXTP", "METGRADE", "GEOLPROV", "COMP"]
    units = {}

    def polys():
        for df in chunks(CA_GDB, "Roxcan", cols):
            for r in df.itertuples(index=False):
                if (clean(r.DOMAIN) or "").lower() not in ("onshore", "ice"): continue  # offshore / oceanic crust polygons reach Iceland and beyond: not loaded
                unit = clean(r.UNIT); prov = clean(r.GEOLPROV); sub = clean(r.SUBRXTP); ep = clean(r.EPOCH); mg = clean(r.METGRADE)
                key = f"{unit or ''}|{prov or ''}|{sub or ''}|{ep or ''}|{mg or ''}"
                if key not in units:
                    ar = ca_age(r.EPOCH, r.PERIOD, r.ERA)
                    agerx = clean(r.AGERXTP)
                    nm = (agerx[0].upper() + agerx[1:] if agerx else None)
                    if nm and sub and not sub.startswith("undivided"): nm += f" ({sub})"
                    if nm and prov: nm += f", {prov}"
                    lith = "; ".join(x for x in [sub, f"{mg} metamorphic grade" if mg else None,
                                                  f"reworked in the {clean(r.REWORKAG)}" if clean(r.REWORKAG) else None] if x) or None
                    desc = "; ".join(x for x in [f"geological province: {prov}" if prov else None,
                                                  "ice-covered area" if clean(r.DOMAIN) == "ice" else None,
                                                  f"country on map: {clean(r.COUNTRY)}" if clean(r.COUNTRY) and clean(r.COUNTRY).lower() != "canada" else None,
                                                  f"compiler: {clean(r.COMP)}" if clean(r.COMP) else None] if x) or None
                    units[key] = dict(region="Canada", source_area=prov, unit_label=unit, unit_name=nm,
                                      lithology_group=CA_GROUP.get((clean(r.RXTP) or "").lower()),
                                      lithology=lith, age_text=ep if ep and not ep.startswith("undivided") else (clean(r.PERIOD) or clean(r.ERA)),
                                      age_max_ma=ar[0] if ar else None, age_min_ma=ar[1] if ar else None,
                                      description=desc, reference="Wheeler et al. 1996, GSC Map 1860A", scale_denominator=5000000)
                yield key, r.geometry
    return units, polys


MAKERS = {"GA": ga_source, "EGDI": egdi_source, "SGMC": sgmc_source, "AK": ak_source, "CA": ca_source}
UCOLS = ["region", "source_area", "unit_label", "unit_name", "lithology_group", "lithology", "age_text", "age_max_ma", "age_min_ma",
         "description", "reference", "scale_denominator"]


# ---------- main ----------
def env():
    e = {}
    for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
        l = l.strip()
        if l and not l.startswith("#") and "=" in l:
            k, v = l.split("=", 1); e[k.strip()] = v.strip().strip('"').strip("'")
    return e


def connect():
    E = env()
    g = psycopg2.connect(host=E["LITHODAT_DB_HOST"], port=E["LITHODAT_DB_PORT"], dbname="interzona_cm", user=E["LITHODAT_DB_USER"],
                         password=E["LITHODAT_DB_PASSWORD"], keepalives=1, keepalives_idle=30)
    c = g.cursor(); c.execute("SET statement_timeout = 0")
    return g, c


if UNDO:
    g, c = connect()
    c.execute("DROP TABLE IF EXISTS core.occurrence_geology_map, core.geology_map_polygons, core.geology_map_units")
    c.execute("DELETE FROM core.data_sources WHERE created_by = %s", (TAG,))
    g.commit(); print("undone"); sys.exit()

if UNDO_SOURCE:
    g, c = connect(); ss = SOURCES[UNDO_SOURCE]["ss"]
    c.execute("DELETE FROM core.occurrence_geology_map m USING core.geology_map_units u WHERE u.unit_id = m.unit_id AND u.source_system = %s", (ss,))
    print("links removed", c.rowcount)
    c.execute("DELETE FROM core.geology_map_polygons WHERE source_system = %s", (ss,)); print("polygons removed", c.rowcount)
    c.execute("DELETE FROM core.geology_map_units WHERE source_system = %s", (ss,)); print("units removed", c.rowcount)
    c.execute("DELETE FROM core.data_sources WHERE created_by = %s AND source_system = %s", (TAG, ss))
    g.commit(); print("source undone", ss); sys.exit()


def link_missing(g, c, sss):
    """Link only occurrences that have no map unit yet to polygons of the given (newly added) sources."""
    t0 = time.time()
    c.execute("""INSERT INTO core.occurrence_geology_map (occurrence_id, unit_id, polygon_id)
                 SELECT DISTINCT ON (o.occurrence_id) o.occurrence_id, p.unit_id, p.polygon_id
                 FROM core.occurrences o JOIN core.geology_map_polygons p ON ST_Intersects(p.geom, o.geom) AND p.source_system = ANY(%s)
                 WHERE o.is_active AND o.geom IS NOT NULL AND coalesce(o.position_accuracy, '') NOT IN ('REGIONAL', 'UNRELIABLE')
                   AND NOT EXISTS (SELECT 1 FROM core.occurrence_geology_map m WHERE m.occurrence_id = o.occurrence_id)
                 ORDER BY o.occurrence_id, ST_Area(p.geom)""", (sss,))
    print("occurrences newly linked", c.rowcount, round(time.time() - t0), "s")
    g.commit()


def link(g, c):
    t0 = time.time()
    c.execute("TRUNCATE core.occurrence_geology_map")
    c.execute("""INSERT INTO core.occurrence_geology_map (occurrence_id, unit_id, polygon_id)
                 SELECT DISTINCT ON (o.occurrence_id) o.occurrence_id, p.unit_id, p.polygon_id
                 FROM core.occurrences o JOIN core.geology_map_polygons p ON ST_Intersects(p.geom, o.geom)
                 WHERE o.is_active AND o.geom IS NOT NULL AND coalesce(o.position_accuracy, '') NOT IN ('REGIONAL', 'UNRELIABLE')
                 ORDER BY o.occurrence_id, ST_Area(p.geom)""")
    print("occurrences linked", c.rowcount, round(time.time() - t0), "s")
    c.execute("CREATE INDEX IF NOT EXISTS occurrence_geology_map_unit_idx ON core.occurrence_geology_map (unit_id)")
    c.execute("GRANT SELECT ON core.geology_map_units, core.geology_map_polygons, core.occurrence_geology_map TO cm_app_readonly")
    g.commit()


if LINK_ONLY:
    g, c = connect(); link(g, c); sys.exit()

if DRY:
    for s in ONLY:
        t0 = time.time(); units, polys = MAKERS[s](); n = bad = 0
        for key, geom in polys():
            n += 1
            if to_multi(geom) is None: bad += 1
        df = pd.DataFrame(units.values())
        print(f"== {s}: polygons {n} (no geometry {bad}), units {len(units)}, {round(time.time() - t0)} s")
        print("   lithology_group:", df.lithology_group.value_counts(dropna=False).to_dict())
        print("   age_max known %.3f, age_min known %.3f, name %.3f, description %.3f" % (df.age_max_ma.notna().mean(), df.age_min_ma.notna().mean(),
              df.unit_name.notna().mean(), df.description.notna().mean()))
        print("   bad age order:", int((df.age_max_ma < df.age_min_ma).sum()))
        print("   sample:", json.dumps(df.sample(2, random_state=3).to_dict("records"), default=str)[:900])
    print("DRY - nothing written"); sys.exit()

g, c = connect()
c.execute("SELECT to_regclass('core.geology_map_units')")
if c.fetchone()[0] is None:
    c.execute(DDL); g.commit()
for s in ONLY:
    t0 = time.time(); meta = SOURCES[s]; ss = meta["ss"]
    c.execute("SELECT count(*) FROM core.geology_map_units WHERE source_system = %s", (ss,))
    if c.fetchone()[0]:
        print(s, "already loaded - skipped (use --undo to reload)"); continue
    units, polys = MAKERS[s]()
    # polygons first into a temp table keyed by unit_key (units dict fills while streaming)
    c.execute("CREATE TEMP TABLE tmp_geo_poly (unit_key text, geom geometry(MultiPolygon, 4326)) ON COMMIT DROP")
    buf = io.StringIO(); n = skipped = 0
    for key, geom in polys():
        m = to_multi(geom)
        if m is None: skipped += 1; continue
        buf.write(tsv(key) + "\t" + wkb.dumps(m, hex=True, srid=4326) + "\n"); n += 1
        if n % 20000 == 0:
            buf.seek(0); c.copy_expert("COPY tmp_geo_poly (unit_key, geom) FROM STDIN", buf); buf = io.StringIO()
            print(f"   {s} {n} polygons", round(time.time() - t0), "s", flush=True)
    buf.seek(0); c.copy_expert("COPY tmp_geo_poly (unit_key, geom) FROM STDIN", buf)
    ub = io.StringIO()
    for key, d in units.items():
        if d["age_max_ma"] is not None and d["age_min_ma"] is not None and d["age_max_ma"] < d["age_min_ma"]:
            d["age_max_ma"], d["age_min_ma"] = d["age_min_ma"], d["age_max_ma"]
        ub.write("\t".join([tsv(ss), tsv(key)] + [tsv(d[k]) for k in UCOLS]) + "\n")
    ub.seek(0); c.copy_expert(f"COPY core.geology_map_units (source_system, unit_key, {', '.join(UCOLS)}) FROM STDIN", ub)
    c.execute("""INSERT INTO core.geology_map_polygons (unit_id, source_system, geom)
                 SELECT u.unit_id, u.source_system, t.geom FROM tmp_geo_poly t JOIN core.geology_map_units u
                 ON u.source_system = %s AND u.unit_key = t.unit_key""", (ss,))
    np_ = c.rowcount
    c.execute("""INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required,
                 attribution_text, is_loaded, licence_status, caveats, evidence_location, evidence_date, is_active, created_by, created_date)
                 VALUES (%s, %s, %s, %s, %s, true, %s, true, %s, %s, %s, %s, true, %s, now())""",
              (ss, meta["publisher"], meta["name"], meta["licence"], meta["url"], meta["attrib"], meta["status"],
               meta.get("caveat", "Regional map at about 1:1M scale: a deposit point is matched to the mapped unit it falls in, which may not be its host rock (small intrusions and contacts are not resolved); lithology_group is a simplified class derived by this platform."),
               meta["ev"], meta.get("date", "2026-12-17"), TAG))
    g.commit()
    print(f"== {s}: {len(units)} units, {np_} polygons (skipped {skipped} empty), {round(time.time() - t0)} s", flush=True)

# Aleutian polygons that cross the 180 meridian come out of the 3338 -> 4326 transform wrapped around the globe: split them at 180
c.execute("""UPDATE core.geology_map_polygons SET geom = ST_Multi(ST_CollectionExtract(ST_MakeValid(ST_WrapX(ST_ShiftLongitude(geom), 180, -360)), 3))
             WHERE ST_XMax(geom) - ST_XMin(geom) > 180""")
print("antimeridian polygons split", c.rowcount); g.commit()
c.execute("CREATE INDEX IF NOT EXISTS geology_map_polygons_geom_idx ON core.geology_map_polygons USING gist (geom)")
c.execute("CREATE INDEX IF NOT EXISTS geology_map_polygons_unit_idx ON core.geology_map_polygons (unit_id)")
c.execute("CREATE INDEX IF NOT EXISTS geology_map_units_group_idx ON core.geology_map_units (lithology_group)")
g.commit()
c.execute("ANALYZE core.geology_map_polygons"); g.commit()
if set(ONLY) <= ADDED_LATER:
    link_missing(g, c, [SOURCES[s]["ss"] for s in ONLY])
    c.execute("GRANT SELECT ON core.geology_map_units, core.geology_map_polygons, core.occurrence_geology_map TO cm_app_readonly"); g.commit()
else:
    link(g, c)
print("done")
