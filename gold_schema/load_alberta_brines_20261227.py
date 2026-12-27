"""Alberta brine and groundwater chemistry (Open Government Licence - Alberta) -> geochem.brine_analyses, one row per water sample.   --dry | --load | --undo
DIG 2023-0019 (288 brines, survey sampling), 2021-0021 (1,081, compilation), 2019-0029 (1,635 lithium records), 2024-0025 (company reports).
The same analysis appears in several releases: the first release in that order wins, the others are dropped when position (0.005 deg) and lithium (2 %) agree.
Zeros are 'not detected or not measured' in these files and are stored as missing. Values below a limit are missing too, with li_limit_mg_l kept for lithium."""
import collections, csv, io, os, re, statistics as S, sys, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from load_gbase_grids_20261222 import connect
import canada_load_common_20261227 as K
csv.field_size_limit(10 ** 8)
A, TAG = "D:/CriticalMineralsDB/Canada/Alberta_AGS_20261227/", "alberta_brines_20261227"
MODE = [a for a in ("--dry", "--load", "--undo") if a in sys.argv]; assert len(MODE) == 1, __doc__
MODE = MODE[0]; con, c = connect(); con.rollback(); con.autocommit = False
if MODE == "--dry": con.set_session(readonly=True)
if MODE == "--undo":
    c.execute("DELETE FROM geochem.brine_analyses WHERE created_by = %s", (TAG,)); print("deleted", c.rowcount); c.execute("DELETE FROM core.data_sources WHERE created_by = %s", (TAG,)); con.commit(); sys.exit()
ION = "li na k ca mg cl so4 hco3 br i b sr ba fe mn si rb cs tds".split()
def rd(z, f):
    raw = zipfile.ZipFile(A + z).read(f)
    try: t = raw.decode("utf-8-sig")
    except UnicodeDecodeError: t = raw.decode("cp1252")
    return list(csv.DictReader(io.StringIO(t, newline=""), delimiter="\t"))
def num(v):
    try: x = float(v)
    except (TypeError, ValueError): return None
    return x if x > 0 else None
def sgn(v):
    try: x = float(v)
    except (TypeError, ValueError): return None
    return x if x > -900 else None
t = lambda v: None if v is None or v.strip() in ("", "-9999", "unknown", "Unknown", "N/A") else re.sub(r"\s+", " ", v).strip()
def day(v):
    m = re.match(r"((?:19|20)\d\d)-(\d{1,2})-(\d{1,2})", v or ""); return "%s-%02d-%02d" % (m[1], int(m[2]), int(m[3])) if m else None
rows, st = [], collections.Counter()
def add(ds, sid, well, unit, wt, la, lo, top, bot, date, src, v, extra=None, notes=None):
    r = dict(dataset=ds, source_sample_id=sid, well_id=well, geologic_unit=unit, water_type=wt, lat=la, lon=lo, depth_from_m=top, depth_to_m=bot, sample_date=date, source_reference=src, notes=notes, li_limit_mg_l=None)
    for k in ION: r[k + "_mg_l"] = num(v.get(k))
    if str(v.get("li", "")).startswith("<"): r["li_limit_mg_l"] = num(v["li"][1:])
    for k in ("density_kg_l", "ph", "delta_7li", "delta_18o", "delta_2h", "sr87_sr86"): r[k] = sgn((extra or {}).get(k))
    rows.append(r)
for r in rd("DIG_2023_0019.zip", "DIG_2023_0019.txt"):
    v = {k: r.get(h) for k, h in dict(li="Li_MS_mg_L", na="Na_mg_L", k="K_mg_L", ca="Ca_mg_L", mg="Mg_mg_L", cl="Cl_mg_L", so4="SO4_mg_L", hco3="HCO3_mg_L", br="Br_mg_L", b="B_mg_L", sr="Sr_mg_L", ba="Ba_mg_L", fe="Fe_MS_mg_L", mn="Mn_mg_L", si="Si_mg_L", rb="Rb_mg_L", cs="Cs_mg_L", tds="TDS_mg_L").items()}
    v["i"] = r.get("I_mg_L")
    add("AGS DIG 2023-0019", r["Sample_ID"], r["UWI_Label"], t(r["GeoUnit"]), "Brine", num(r["BH_Lat83"]), -abs(float(r["BH_Long83"])), num(r["T_PZ_TVD_m"]), num(r["B_PZ_TVD_m"]), day(r["Date_Smpd"]), "AGS sampling 2021-2022", v,
        dict(density_kg_l=r["Dens_kg_L"], ph=r["pH"], delta_7li=r["d7Li"], delta_18o=r["d18O_VSMOW"], delta_2h=r["d2H_VSMOW"], sr87_sr86=r["87Sr_86Sr"]), "; ".join(x for x in (t(r["FieldName"]) and "field " + r["FieldName"], t(r["Anal_com"])) if x))
for n, r in enumerate(rd("DIG_2021_0021.zip", "DIG_2021_0021.txt"), 1):
    d = num(r["Depth_m"]); bad = d is not None and d > 7000; la, lo = sgn(r["Lat_NAD83"]), num(str(r["Long_NAD83"]).lstrip("-"))
    v = {k: r.get({"li": "Li_mg_L", "tds": "TDS_mg_L", "so4": "SO4_mg_L", "hco3": "HCO3_mg_L"}.get(k, k.capitalize() + "_mg_L")) for k in ION}
    add("AGS DIG 2021-0021", str(n), t(r["Well_ID"]), t(r["GeoUnit"]), "Formation water", la, -lo if lo and lo < 1000 else None, None if bad else d, None if bad else d, None, t(r["Source"]), v,
        dict(density_kg_l=r["Dens_kg_L"], ph=r["pH"], delta_18o=r["delta_18O"], delta_2h=r["delta_2H"], sr87_sr86=r["87Sr_86Sr"]), f"depth given as {d:g} m, not plausible" if bad else None)
for r in rd("DIG_2019_0029.zip", "Lithium_Content_Groundwater_Formation-Water_Alberta.txt"):
    a, b = num(r["T_Depth_m"]), num(r["B_Depth_m"])
    if r["Li_mg_L"].strip() in ("0", "0.0", "0.00"): st["2019-0029: lithium given as zero, kept as missing"] += 1
    add("AGS DIG 2019-0029", r["AGS_LITHID"], t(r["UWI"]) or t(r["Site_ID"]), t(r["Geo_Unit"]), "Formation water or groundwater", num(r["Lat_NAD83"]), sgn(r["Long_NAD83"]), a, b, day(r["Date_Samp"]), t(r["Report_No"]), {"li": r["Li_mg_L"]}, None, t(r["Comments"]))
G = collections.defaultdict(list); C5 = rd("DIG_2024_0025_0.zip", next(n for n in zipfile.ZipFile(A + "DIG_2024_0025_0.zip").namelist() if n.lower().endswith(".txt") and "metadata" not in n and "2024_0025" in n and "ater" in n))
for r in C5:
    if r["QAQC_desc"] != "Submitted sample": st["2024-0025: " + r["QAQC_desc"].lower() + " left out"] += 1; continue
    if "carbon" in (r["Sample_frn"] or ""): st["2024-0025: activated carbon fraction left out"] += 1; continue
    G[(r["Data_src"], r["Loc_name"], r["Sample_nme"], r["Sample_dt"], r["Lat_NAD83"], r["Long_NAD83"])].append(r)
OPT = lambda e: [(e + "_mgL", 1), (e + "_D_mgL", 1), (e + "_ppm", 1), (e + "_ugLppb", 1e-3), (e + "_ugL", 1e-3)]
for (src, loc, nm, d, la, lo), g in G.items():
    v = {}
    for k in ION:
        e = {"tds": "TDS", "so4": "SO4", "hco3": "HCO3"}.get(k, k.capitalize()); lim = None
        for h, f in OPT(e):
            vals = [r[h].strip() for r in g if r.get(h, "-9999") not in ("-9999", "")]
            x = [y * f for y in map(num, vals) if y]
            if x:
                v[k] = S.median(x)
                if max(x) > 1.5 * min(x): st["2024-0025: repeat readings of one sample differ by over 50 % (median kept)"] += 1
                break
            if vals and vals[0].startswith("<") and lim is None: lim = "<%g" % (float(vals[0][1:]) * f)
        if k not in v and lim: v[k] = lim
    if not any(num(x) or str(x).startswith("<") for x in v.values()): st["2024-0025: samples with none of the ions we keep"] += 1; continue
    la, lo = float(la), float(lo); r = g[0]
    if la < -90: la = lo = None
    ph = [x for x in (num(q.get("pH")) for q in g) if x]
    add("AGS DIG 2024-0025", nm, t(loc), t(r["Frm_src"]), t(r["Material"]) or "Water", la, lo, None, None, day(d), "assessment report " + src[4:], v, dict(ph=ph[0] if ph else None), "; ".join(x for x in (t(r["OG_fld_pool"]), "date may be the year only" if d.endswith("-01-01") else None) if x) or None)
# repeats between releases, and a unit check on the overlap
grid, keep, ratio = collections.defaultdict(list), [], collections.defaultdict(list)
for r in rows:
    if not any(r[k + "_mg_l"] for k in ION) and not r["li_limit_mg_l"]: st[r["dataset"][4:] + ": no usable value"] += 1; continue
    li, dup = r["li_mg_l"], None
    if r["lat"]:
        a, b = round(r["lat"] / .005), round(r["lon"] / .005)
        for o in (o for i in (-1, 0, 1) for j in (-1, 0, 1) for o in grid[(a + i, b + j)] if o["dataset"] != r["dataset"]):
            if li and o["li_mg_l"]:
                ratio[(r["dataset"], o["dataset"])].append(li / o["li_mg_l"])
                if abs(li / o["li_mg_l"] - 1) <= .02: dup = o
        if dup: st[f"{r['dataset'][4:]}: same analysis already in {dup['dataset'][4:]}"] += 1; continue
        grid[(a, b)].append(r)
    else: st[r["dataset"][4:] + ": kept without a position"] += 1
    keep.append(r)
ex = collections.Counter(tuple(str(v) for k, v in r.items() if k not in ("source_sample_id", "notes")) for r in keep)
print("exact repeats inside a release (kept, reported):", sum(v - 1 for v in ex.values() if v > 1))
for k, v in sorted(st.items()): print(f"  {k:95s}{v:7,}")
print("TOTAL", len(keep), collections.Counter(r["dataset"] for r in keep)); print("with lithium", sum(1 for r in keep if r["li_mg_l"]), "| over 50 mg/L", sum(1 for r in keep if (r["li_mg_l"] or 0) > 50), "| over 75", sum(1 for r in keep if (r["li_mg_l"] or 0) >= 75))
print("lithium ratio at the same place:", {k: (len(v), round(S.median(v), 3), sum(1 for x in v if x > 5 or x < .2)) for k, v in ratio.items()})
print("outside Alberta box:", sum(1 for r in keep if r["lat"] and not (48.99 < r["lat"] < 60.01 and -120.01 < r["lon"] < -109.99)))
# charge balance finds unit slips where every main ion is present
EQ = dict(na=22.99, k=39.1, ca=20.04, mg=12.15, cl=35.45, so4=48.03, hco3=61.02); bal = []
for r in keep:
    x = {k: (r[k + "_mg_l"] or 0) / w for k, w in EQ.items()}
    if x["na"] and x["cl"] and x["ca"]:
        p, m = x["na"] + x["k"] + x["ca"] + x["mg"], x["cl"] + x["so4"] + x["hco3"]; q = (p - m) / (p + m); bal.append((q, r))
        if abs(q) > .2: r["quality_flag"] = "main ions do not balance (over 20 %): treat with care"
    s = sum(r[k + "_mg_l"] or 0 for k in ("na", "ca", "mg", "cl"))
    if r["tds_mg_l"] and s and (r["tds_mg_l"] < .5 * s or (r["tds_mg_l"] > 450000)): r["quality_flag"] = "dissolved solids do not fit the main ions"
print("charge balance:", len(bal), "checked; within 10 %", sum(abs(q) <= .1 for q, _ in bal), "; over 20 %", sum(abs(q) > .2 for q, _ in bal), collections.Counter(r["dataset"] for q, r in bal if abs(q) > .2))
print("flags:", collections.Counter(r.get("quality_flag") for r in keep)); print("top lithium:", [(r["li_mg_l"], r["dataset"][8:], r["geologic_unit"], r["well_id"]) for r in sorted(keep, key=lambda r: -(r["li_mg_l"] or 0))[:12]])
if MODE == "--dry": print("DRY RUN: nothing written"); con.close(); sys.exit()
from psycopg2.extras import execute_values
num_cols = [k + "_mg_l" for k in ION] + ["li_limit_mg_l", "density_kg_l", "ph", "delta_7li", "delta_18o", "delta_2h", "sr87_sr86", "depth_from_m", "depth_to_m"]
c.execute("CREATE TABLE IF NOT EXISTS geochem.brine_analyses (brine_analysis_id bigserial PRIMARY KEY, dataset text NOT NULL, source_sample_id text, well_id text, geologic_unit text, water_type text, sample_date date, source_reference text, notes text, quality_flag text, "
          + ", ".join(x + " double precision" for x in num_cols) + ", jurisdiction_id integer REFERENCES core.jurisdictions, geom geometry(Point,4326), created_by text NOT NULL, created_at timestamptz NOT NULL DEFAULT now())")
c.execute("CREATE INDEX IF NOT EXISTS brine_analyses_geom_idx ON geochem.brine_analyses USING gist (geom)")
c.execute("COMMENT ON TABLE geochem.brine_analyses IS 'Brine, formation-water and groundwater analyses, one row per sample, mg/L. Missing means not measured, not detected or given as zero; never read it as zero. quality_flag marks analyses to treat with care.'")
c.execute("GRANT SELECT ON geochem.brine_analyses TO cm_app_readonly")
cols = ["dataset", "source_sample_id", "well_id", "geologic_unit", "water_type", "sample_date", "source_reference", "notes", "quality_flag"] + num_cols
execute_values(c, f"INSERT INTO geochem.brine_analyses ({', '.join(cols)}, jurisdiction_id, geom, created_by) VALUES %s",
    [tuple(r.get(k) for k in cols) + ((1074 if r["lat"] and 48.99 < r["lat"] < 60.01 and -120.01 < r["lon"] < -109.99 else None), r["lon"], r["lat"], TAG) for r in keep], template="(" + ",".join(["%s"] * (len(cols) + 1)) + ",ST_SetSRID(ST_MakePoint(%s,%s),4326),%s)", page_size=1000)
K.credit(c, TAG, "CANADA_AB_BRINES", "Alberta Energy Regulator / Alberta Geological Survey", "Brine, formation-water and groundwater chemistry, AER/AGS Digital Data 2019-0029, 2021-0021, 2023-0019 and 2024-0025", "Open Government Licence - Alberta", "https://open.alberta.ca/licence",
    "Contains information licensed under the Open Government Licence – Alberta. Source: Alberta Energy Regulator / Alberta Geological Survey, Digital Data 2019-0029, 2021-0021, 2023-0019 and 2024-0025; reformatted and quality-flagged by Interzona.",
    "Cleared: metadata of each release names the licence; owner confirmed commercial use from the official page 27 Dec 2026", "Compiled from many laboratories and years; repeats between releases removed; zeros stored as missing", A)
con.commit(); print("LOADED", len(keep)); con.close()
