"""Alberta Geological Survey releases (Open Government Licence - Alberta): company assessment-report data and AGS laboratory rock analyses.

  --dry   read, apply every rule, print counts (read-only session)     --load   one transaction     --undo   remove everything added

CANADA_AB_MAR       DIG 2024-0022 (drill holes + assays), 0023 (outcrop), 0024 (sediment and soil), 0026 (measured sections): typed in from 1954-2022 reports; AGS warns of
                    transcription and unit errors. -9999 = not given. Submitted standards, blanks and duplicates are not loaded.
CANADA_AB_AGS_ROCK  DIG 2023-0016, 2023-0020, 2025-0001, 2026-0001, 2026-0002: the survey's own analyses. Standards and re-runs are not loaded.
"""
import collections, csv, io, os, re, statistics, sys, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from load_gbase_grids_20261222 import connect
import canada_load_common_20261227 as K
csv.field_size_limit(10 ** 8)
A, TAG = "D:/CriticalMineralsDB/Canada/Alberta_AGS_20261227/", "alberta_20261227"
MODE = [a for a in ("--dry", "--load", "--undo") if a in sys.argv]; assert len(MODE) == 1, __doc__
MODE = MODE[0]
con, c = connect(); con.rollback(); con.autocommit = False
if MODE == "--dry": con.set_session(readonly=True)
c.execute("SET statement_timeout = 0")
if MODE == "--undo": K.undo(c, TAG, [("CANADA_AB_MAR", "canada_ab_mar"), ("CANADA_AB_AGS_ROCK", "canada_ab_ags_rock")]); con.commit(); print("UNDONE"); sys.exit()
LIM = K.limits(c); LIM.update(S=100, U=85, U3O8=100)      # native sulphur was explored for in Alberta; uraninite boulders
c.execute("SELECT analyte_code FROM geochem.analytes"); AN = {r[0] for r in c.fetchall()}


def rd(z, n):
    raw = zipfile.ZipFile(A + z).read(n)
    try: s = raw.decode("utf-8-sig")
    except UnicodeDecodeError: s = raw.decode("cp1252")
    return csv.DictReader(io.StringIO(s, newline=""), delimiter="\t")


t = lambda v: None if v is None or v.strip() in ("", "-9999", "-9999.0", "-9999.00", "N/A", "Unknown", "UNKNWN") else re.sub(r"\s+", " ", v).strip()
def n(v):
    try: x = float(v)
    except (TypeError, ValueError): return None
    return None if x <= -9999 else x
firm = lambda v: t(v) if t(v) and v != "Hughes, Baker" and not re.match(r"[A-Z][\w'-]+, [A-Z][\w.]*$", v.strip()) and v != "N, A" else None   # people's names are left out: the licence does not cover personal information
day = lambda v: v[:10] if v and re.match(r"(19|20)\d\d-\d\d-\d\d", v) else None
inside = lambda la, lo: la is not None and lo is not None and 48.9 < la < 60.1 and -120.1 < lo < -109.9

# ------------------------------------------------------------------ methods: basis P = partial or not stated, T = total or near total
FAM = [("MULTI", "T", r"mult inaa", "INAA and four-acid ICP combined"), ("ENZ", "P", r"enzym|ezl|enz-ms", "Enzyme leach (very weak)"), ("MMI", "P", r"\bmmi", "Mobile metal ion leach (very weak)"),
       ("RESID", "P", r"post leach|leach_td|leach\+td|leach residue", "Total digestion of residue left after a leach"),
       ("CN", "P", r"^[^|]*(cyanid|oxixing|cn-l)", "Cyanide leach"), ("LEACH", "P", r"^[^|]*(soluble|leach|solution)", "Water-soluble or other weak leach"), ("LA", "P", r"la-icp", "Laser ablation: spot or bead, not whole rock"),
       ("FUS", "T", r"fus-|fus\b|libo2|lf200|ms81|borate", "Lithium borate fusion"), ("XRF", "T", r"xrf|xf100", "XRF"), ("FA", "T", r"^fa\b|^fa-|fire|nickel.?sul", "Fire assay"),
       ("AR", "P", r"partial|aqua|hcl/hno3|hno3:hcl|hcl-hno3|\bar-|aq200", "Aqua regia or other partial digestion"), ("4A", "T", r"total|hf/|hf-|hfmn|ms61|\btd-", "Four-acid digestion"),
       ("INAA", "T", r"inaa|\bnaa", "Neutron activation"), ("CS", "T", r"leco|\bir\b|organic", "Combustion carbon and sulphur")]
def fam(r):
    s = "|".join(r.get(k) or "" for k in ("Methd_code", "Methd_dgsn", "Methd_desc")).lower().strip()
    for f, b, p, d in FAM:
        if re.search(p, s): return f, b, d
    return "UNK", "P", "Digestion or method not stated"


M = K.Source("CANADA_AB_MAR", "canada_ab_mar", TAG, "AGS_MAR")
SKIPEL = re.compile(r"_(KeV|vpc|cnt|hi|lo|rat|mg|ug|g|oz|mgL|ozst)$|^(Calc|Hemt|Illite|IllSme|Kaol|Mica|Pyrite|Qrtz|Sidrit|Chlort|Dolomt|Gypsum|Halite|Felds[KP]|Barite|Anhdrt|Apatit|Aragnt|Brthrn|Smectt|Oxides|Carnal|KCl|KCl_Ca|KCl_Sy|MgCl2|CaSO4|"
                    r"AcdIns|Insols|Moistr|R2O3|Na2OK|MgOCaO|P2O3|pH)(_|$)")
UNIT = {"pct": "%", "ppm": "ppm", "ppb": "ppb", "ozt": "oz/t", "t": "oz/t"}
SPOT = {("MAR_19960002", e) for e in "Os Ir Ru Rh Pd Pt Re Au Hg Te Ag Ga Ge In Sb Se Cd".split()}
PRECIOUS = {"Au", "Ag", "Pt", "Pd", "Rh", "Ir", "Os", "Ru"}
ODDLAB = re.compile(r"auric|chauncey|heidlebaugh", re.I); ODDREP = {"MAR_19950002", "MAR_19960002", "MAR_19960005", "MAR_20000008", "MAR_20010003"}
ASPCT = {("MAR_19980001", "Al"), ("MAR_19980007", "Fe2O3"), ("MAR_20180016", "Ca"), ("MAR_20170008", "Ca"), ("MAR_20170008", "P"), ("MAR_20070021", "Ca"), ("MAR_20150005", "Al")}


def doubt(src, lab, f, e, u, x, q, pct):
    """reason a value is kept but left out of statistics; every named report was looked at in the trial run"""
    if pct > LIM.get(e, 100): return "impossible as given: unit or typing error in the source"
    if f == "LA" and (src, e) in SPOT: return "laser ablation spot or bead result, not a whole-rock value"
    if e in PRECIOUS and q != "<" and (ODDLAB.search(lab or "") or (src in ODDREP and pct >= 0.3e-4)): return "precious-metal claim from a non-standard method or laboratory, far above standard assays in the area; not confirmed"
    if src == "MAR_19950022" and e in ("Au", "Sn", "W", "Mo", "Lu"): return "same round value in every sample: probably detection limits or shifted columns"
    if src == "MAR_19950026" and e == "Ir" and q != "<": return "several ppm iridium in lake sediment: probably ppb"
    if u == "ppm" and (src, e) in ASPCT and x < 40: return "looks like percent entered as ppm"
    if e == "Tl" and u == "%": return "probably titanium typed as thallium"
    if src == "MAR_20070013" and e == "U" and u == "%": return "ppm entered as percent"
    if src in ("MAR_20120020", "MAR_20130004") and f == "XRF" and u == "%" and e in ("Au", "Ag", "Pd", "Cd", "Se", "Bi"): return "trace metal by XRF in potash core at the noise level"
    if src == "MAR_19890003" and (e == "Ni" and x > 1e5 or e == "As" and x > 1e5): return "over 10,000 times the rest of the report: typing error"
    if src == "MAR_19980001" and e == "Hf" and f == "INAA" and x < 0.1: return "hundreds of times below every other hafnium value: unit doubtful"
    if e == "Au" and u == "ppm" and ((src == "MAR_20000014" and x >= 4) or (src == "MAR_19990028" and x >= 1)): return "ppm gold far above other assays of the same rocks: probably ppb"
    if (src, e) in {("MAR_19980007", "TiO2"), ("MAR_19980007", "K2O"), ("MAR_20020003", "TiO2"), ("MAR_19950024", "Ag")} and u == "ppm": return "tens to thousands of times below every other report: unit doubtful"
    if src == "MAR_19980001" and e == "Au" and f == "UNK" and u == "ppm" and x >= 5 and "Intertek" in (lab or ""): return "limits of the same rows are 1,000 times too high (iridium under 100 ppm): probably ppb"
    if src == "MAR_20070018" and e == "P" and u == "ppm" and x < 1: return "looks like percent entered as ppm"
    if q == "<" and u == "%" and e == "Bi": return "detection limit unit doubtful"
    return None


seen, raw_rows, NOENTRY = set(), [], collections.Counter()


def column(col):
    """source column -> analyte, unit (None when it is not a concentration we keep)"""
    if SKIPEL.search(col) and not col.endswith("_toz_t"): return None
    p = col.split("_"); e, u = p[0], UNIT.get(p[-1])
    if u is None or e not in AN: return "?" if u else None
    return e, u


def add(key, r, cols):
    f, b, d = fam(r); pk = "AB-MAR-" + f; M.packages[pk] = ("Alberta assessment reports: " + d[0].lower() + d[1:], b, d + "; grouped from the method recorded in the report")
    lab = t(r["Lab_name"]); code = t(r["Methd_code"]) or "not stated"; src = r["Data_src"]
    for col, cu in cols:
        v = (r[col] or "").strip()
        if v in ("-9999", "", "-9999.0"): continue
        if cu is None: M.st["results left out: mineral percentage, salt calculation, X-ray counts or weight units"] += 1; continue
        if cu == "?": NOENTRY[col] += 1; M.st["results left out: analyte or compound we have no entry for"] += 1; continue
        e, u = cu; q = v[0] if v[0] in "<>" else None; x = n(v.lstrip("<>~ "))
        if x is None: M.st["results left out: not a number"] += 1; continue
        if x <= 0: M.st["results left out: zero or negative"] += 1; continue
        k = (key, code, e, u, q, x)
        if k in seen: M.st["results left out: exact repeat of the same sample, method and value"] += 1; continue
        seen.add(k); x = float("%.6g" % x); why = None; pct = x * {"%": 1, "ppm": 1e-4, "ppb": 1e-7, "oz/t": 0.0034286}[u]; dl = re.match(r"([\d.]+)\s*(ppm|ppb|pct)$", r.get("L_dtct_lim") or "")
        why = doubt(src, lab, f, e, u, x, q, pct)
        lim = x if q == "<" else None
        if lim is None and dl and UNIT[dl.group(2)] == u and 0 < float(dl.group(1)) <= x: lim = float(dl.group(1))
        note = why or ("ounces per ton; the source does not say which ton" if u == "oz/t" else None)
        raw_rows.append([key, pk, e, u, x, lim, x if q == ">" else None, q, (src + " | " + code + (" | " + lab if lab else ""))[:100], note, K.status(q, why)])


def qc(r):
    s = r.get("QAQC_desc") or "Submitted sample"
    if s in ("Submitted sample", "Unknown", "-9999", ""): return True
    M.st["rows left out: " + s.lower()] += 1; return False


# drill holes
det = list(rd("DIG_2024_0022_0.zip", "DIG_2024_0022_Drillhole_Details.txt")); sq = lambda s: re.sub(r"[^A-Z0-9]", "", s.upper()); alt = collections.defaultdict(set)
DT = {"Diamond": "DIAMOND", "Auger": "AUGER", "Reverse Circulation": "RC", "Rotary": "ROTARY", "Percussion": "PERCUSSION", "Vibrasonic": "SONIC", "Sonic": "SONIC"}; at = collections.Counter()
for r in det:
    did = r["AGS_ID"].strip(); reps = [x.strip() for x in r["Data_src"].split(",")]; la, lo = n(r["Lat_NAD83"]), n(r["Long_NAD83"]); ok = inside(la, lo)
    if not ok: M.st["holes with no usable position"] += 1
    dep, az, dip = n(r["Total_dpth"]), n(r["Azimuth"]), n(r["Survey_dip"]); dep = dep if dep and dep > 0 else None
    if dep is None: M.st["holes with no depth"] += 1
    if ok: at[(round(la, 4), round(lo, 4))] += 1
    ty = t(r["Drill_type"]); d = day(r["Drill_date"]); z = n(r["Elvtn_grnd"])
    if ty == "Seismic": M.st["holes that are seismic shot holes"] += 1
    M.holes[did] = [did, r["DH_name"].strip(), None, None, DT.get(ty, "UNKNOWN"), ty, "seismic shot hole" if ty == "Seismic" else "mineral exploration", d, dep, az if az is not None and 0 <= az <= 360 and dip != -90 else None,
        dip if dip is not None and -90 <= dip <= 0 else None, z if z and z > 100 else None, la if ok else None, lo if ok else None, n(r["E_10TM83"]), n(r["N_10TM83"]), "NAD83 / Alberta 10-TM (EPSG:3400)" if ok else None, None,
        "from the assessment report", None, None, "; ".join(x for x in ["mineral assessment report " + ", ".join(x[4:] for x in reps), f"driller {t(r['Contractor'])}" if firm(r["Contractor"]) else "", "year only" if d and d.endswith("-01-01") else "", re.sub(r"[;,. ]*logged by:? *[A-Z][\w.]*( [A-Z][\w.'-]*)*", "", t(r["DH_note"]) or "", flags=0).strip()] if x)]
    for x in reps: alt[(x, sq(r["DH_name"]))].add(did)
M.st["holes sharing a position with another hole (possible repeats between reports)"] = sum(v for v in at.values() if v > 1)
R = rd("DIG_2024_0022_0.zip", "DIG_2024_0022_Drillhole_Assay_Data.txt"); h = R.fieldnames; cols = [(x, column(x)) for x in h[h.index("AcdIns_pct"):h.index("Compiler")]]
for r in R:
    if not qc(r): continue
    nm = t(r["DH_name"])
    if nm is None: M.st["assay rows left out: no hole name"] += 1; continue
    a = alt.get((r["Data_src"], sq(nm)), ())
    if len(a) != 1: M.st["assay rows left out: hole not listed" if not a else "assay rows left out: two holes with that name in the report"] += 1; continue
    did = next(iter(a))
    H = M.holes[did]
    if H[12] is None: M.st["assay rows left out: hole has no position"] += 1; continue
    a, b = n(r["Smpl_int_t"]), n(r["Smpl_int_b"]); key = "|".join([did, r["Sample_nme"].strip(), str(a), str(b)])
    if key not in M.samples:
        note = "; ".join(x for x in [f"assessment report {r['Data_src'][4:]}", t(r["Sample_nte"]) or "", "sampled depth not given" if a is None else ""] if x)
        if a is not None and b is not None and b < a: a, b = b, a
        M.samples[key] = [key, {"DIAMOND": "CORE_SAMPLE", "RC": "CHIPS_RC", "AUGER": "CHIPS_AUGER", "ROTARY": "CHIPS_ROTARY", "PERCUSSION": "CHIPS_PERCUSSION", "SONIC": "CORE_SONIC"}.get(H[4], "DRILL_SAMPLE"), H[5], H[12], H[13], t(r["Sample_nme"]), t(r["Sample_nme"]), note[:900],
            "DRILLHOLE_INTERVAL", a, b, day(r["Sample_dt"]) or day(r["Cert_date"]), did]
    add(key, r, cols)
del R
# surface sets
ROCK = {"Chip": "ROCK_CHIP", "Grab": "ROCK_GRAB", "Boulder": "ROCK_FLOAT", "Outcrop": "ROCK_OUTCROP", "Bedrock": "ROCK_OUTCROP"}
SED = {"Soil - B horizon": "SOIL_B", "Soil - A horizon": "SOIL_A", "Soil": "SOIL_SAMPLE", "Clay - A-B horizons": "SOIL_SAMPLE", "Glacial till": "TILL_SAMPLE", "Unknown": "SAMPLE_UNKNOWN", "-9999": "SAMPLE_UNKNOWN", "": "SAMPLE_UNKNOWN"}
for lab, z, f, first, typ in (("outcrop", "DIG_2024_0023_0.zip", "DIG_2024_0023_Outcrop_Geochemistry.txt", "AcdIns_pct", lambda m: ROCK.get(m, "ROCK_SAMPLE")),
                              ("sediment", "DIG_2024_0024_0.zip", "DIG_2024_0024_Sediment_Geochemistry.txt", "Ag_ozt", lambda m: SED.get(m, "SEDIMENT_SAMPLE")),
                              ("section", "DIG_2024_0026_0.zip", "DIG_2024_0026_Section_Logs_and_Geochemistry.txt", "AcdIns_pct", lambda m: ROCK.get(m, "ROCK_SAMPLE"))):
    R = rd(z, f); h = R.fieldnames; cols = [(x, column(x)) for x in h[h.index(first):h.index("Compiler")]]
    for r in R:
        if not qc(r): continue
        la, lo = n(r["Lat_NAD83"]), n(r["Long_NAD83"])
        if not inside(la, lo): M.st[f"{lab} rows left out: no position, or outside Alberta"] += 1; continue
        a, b = n(r.get("Smpl_int_t")), n(r.get("Smpl_int_b")); key = "|".join([lab, r["Data_src"], (r["Loc_name"] or "").strip(), r["Sample_nme"].strip(), str(a), str(b), f"{la:.5f}", f"{lo:.5f}"])
        if key not in M.samples:
            M.samples[key] = [key, typ(r["Material"].strip()), t(r["Material"]), la, lo, t(r["Sample_nme"]), t(r["Sample_nme"]), "; ".join(x for x in [f"assessment report {r['Data_src'][4:]}", f"place {t(r['Loc_name'])}" if t(r["Loc_name"]) else "",
                t(r.get("Strat_unit")) or "", t(r.get("Sample_dsc")) or "", t(r["Sample_nte"]) or "", "suction dredge: may be a concentrate" if r["Material"] == "Suction dredge" else ""] if x)[:900], "SURFACE", a, b, day(r["Sample_dt"]) or day(r["Cert_date"]), None]
        add(key, r, cols)
# group screen: one report + method + element far away from every other report with the same kind of method
F = {"%": 1e4, "ppm": 1, "ppb": 1e-3, "oz/t": 34.286}; grp, allv = collections.defaultdict(list), collections.defaultdict(list)
for r in raw_rows:
    if r[7] is None and r[10] == "DETECTED": grp[(r[8].split(" | ")[0], r[1], r[2], r[3])].append(r[4] * F[r[3]])
for (s, p, e, u), v in grp.items(): allv[(e, p in ("AB-MAR-ENZ", "AB-MAR-MMI", "AB-MAR-LEACH", "AB-MAR-CN"))].append(statistics.median(v))
odd = []
for (s, p, e, u), v in grp.items():
    if len(v) < 5: continue
    m = statistics.median(v); a = statistics.median(allv[(e, p in ("AB-MAR-ENZ", "AB-MAR-MMI", "AB-MAR-LEACH", "AB-MAR-CN"))])
    if m > 40 * a or m < a / 60: odd.append((round(m / a, 4), s, p[7:], e, u, len(v), round(m, 4), round(a, 4)))
M.results = raw_rows

# ------------------------------------------------------------------ AGS laboratory analyses
L = K.Source("CANADA_AB_AGS_ROCK", "canada_ab_ags_rock", TAG, "AGS_ROCK")
PK = {"": ("XRF", "T", "fusion XRF or ICP majors and LOI"), "FUS": ("FUS", "T", "fusion ICP-MS and ICP-OES"), "4A": ("4A", "T", "four-acid ICP"), "MA": ("4A", "T", "four-acid ICP"), "GE": ("4A", "T", "four-acid ICP")}
unk = collections.Counter()
for z, f in (("DIG_2023_0016.zip", "DIG_2023_0016_Inorganic_Whole-Rock_Geochemistry.txt"), ("DIG_2023_0020.zip", "DIG_2023_0020_Inorganic_Whole-Rock_Geochemistry.txt"), ("DIG_2025_0001.zip", "DIG_2025-0001_Shield_Whole_Rock_Lithochemistry.txt"),
             ("DIG_2026_0001.zip", "DIG_2026-0001_Inorganic_Whole-Rock_Geochemistry.txt"), ("DIG_2026_0002.zip", "DIG_2026-0002_Data.txt")):
    rel = f[:13].replace("_", "-", 2).replace("DIG-", "DIG "); R = rd(z, f); cols = []
    coal = {r["UWI"].strip(): r for r in rd(z, "DIG_2026-0002_Core_List.txt")} if "2026-0002" in rel else {}
    for h in R.fieldnames:
        p = h.split("_")
        if h == "Fe2O3(T)_pct": cols.append((h, "FETO3", "%", PK[""])); continue
        if p[-1] in ("pct", "ppm", "ppb") and p[0] in AN and p[0] not in ("Sum",) and not (len(p) == 3 and p[1] in ("org", "g", "ol")):
            m = p[1] if len(p) == 3 and p[1] != "tot" else ""
            if m not in PK: unk[(rel, m)] += 1; PK[m] = ("4A", "T", "multi-acid ICP")
            cols.append((h, p[0], UNIT[p[-1]], PK[m]))
        else: unk[(rel, "column not used: " + h)] += 1
    for r in R:
        ty = " ".join((r.get(k) or "") for k in ("Site_type", "Samp_type", "Smpl_type", "Original", "Sample_type", "Type")).lower()
        if coal and r["UWI"].strip() in coal:
            w = coal[r["UWI"].strip()]; ft = 0.3048 if r["OUM"].strip() == "F" else 1; r.update(Lat_NAD83=w["Lat_NAD83"], Long_NAD83=w["Long_NAD83"], UWI_label=r["UWI"], Site_name=f"hole {w['Hole_name']}, {w['Company']}", Geo_unit=w["GFA"], Lab_file=r["Rep_num"])
            for k in ("Top_depth", "Bot_depth"): r[k] = str(round(n(r[k]) * ft, 2)) if n(r[k]) is not None else "-9999"
        if re.search(r"standard|crm|oreas|re-run|blank|duplicate", ty): L.st[f"{rel}: standards, blanks and re-runs left out"] += 1; continue
        la, lo = n(r.get("Lat_NAD83")), n(r.get("Long_NAD83"))
        if not inside(la, lo): L.st[f"{rel}: rows left out, no position"] += 1; continue
        a, b = n(r.get("Upr_dpth_m") or r.get("Depth_m") or r.get("Top_depth")), n(r.get("Lwr_dpth_m") or r.get("Depth_m") or r.get("Bot_depth")); core = a is not None or "core" in ty or "well" in ty; sid = r["Sample_ID"].strip()
        key = f"{rel}|{sid}" + (f"|{r['Dup_ID']}" if t(r.get("Dup_ID")) else "")
        if key in L.samples: key += f"|{a}|{len(L.samples)}"; L.st[f"{rel}: repeated sample numbers kept apart"] += 1
        L.samples[key] = [key, "CORE_SAMPLE" if core else "ROCK_FLOAT" if "float" in ty else "CHANNEL_SAMPLE" if "channel" in ty else "ROCK_OUTCROP", t(r.get("Site_type2") or r.get("Samp_type") or r.get("Smpl_type")), la, lo, sid, sid,
            "; ".join(x for x in [f"AER/AGS {rel}", f"well {t(r.get('UWI_label'))}" if t(r.get("UWI_label")) else "", t(r.get("Site_name") or r.get("Well_name")) or "", t(r.get("Geo_unit")) or "", t(r.get("Lithology") or r.get("Obs_litho")) or ""] if x)[:900],
            "DRILLHOLE_INTERVAL" if core else "SURFACE", a, b, day(r.get("Date_clctd") or r.get("Visit_date")), None]
        for col, e, u, (pk, bs, d) in cols:
            v = (r[col] or "").strip()
            if v in ("", "-9999", "N.R.", "I.S.", "IS", "NR"): continue
            if v == "<LDL": L.st["results left out: below detection, limit not given in the row"] += 1; continue
            q = v[0] if v[0] in "<>" else None; x = n(v.lstrip("<>~ "))
            if x is None: L.st["results left out: not a number"] += 1; continue
            if x <= 0: L.st["results left out: zero or negative"] += 1; continue
            L.packages["AB-AGS-" + pk] = ("Alberta Geological Survey rock analyses: " + d, bs, "See the detection-limit file of each release")
            why = "impossible as given" if x * {"%": 1, "ppm": 1e-4, "ppb": 1e-7}[u] > LIM.get(e, 100) else None
            L.results.append([key, "AB-AGS-" + pk, e, u, x, x if q == "<" else None, x if q == ">" else None, q, (t(r.get("Lab_file") or r.get("Batch")) or rel), why, K.status(q, why)])
K.report(c, M); K.report(c, L)
if MODE == "--dry":
    print("\nflagged:", collections.Counter(r[9] for r in M.results if r[10] == "SUSPECT")); print("\nno entry for:", dict(NOENTRY)); print("\nAGS columns not used:", sorted({k[1][17:] for k in unk if k[1].startswith("column")}), [k for k in unk if not k[1].startswith("column")])
    print("\nreport-level outliers (ratio, report, method, element, unit, n, median ppm, usual ppm):"); [print("  ", o) for o in sorted(odd)]
    print("\nimpossible:", collections.Counter((r[8].split(" | ")[0], r[2], r[3]) for r in M.results if r[9] and r[9].startswith("impossible")).most_common(60))
    print("\nDRY RUN: nothing written"); con.close(); sys.exit()
K.load(c, M, "limits from < values or the report's stated limit; impossible percentages and laser spot results SUSPECT"); K.load(c, L, "limits from < values")
T = ("Open Government Licence - Alberta", "https://open.alberta.ca/licence", "Contains information licensed under the Open Government Licence – Alberta. Source: Alberta Energy Regulator / Alberta Geological Survey, {}; reformatted and quality-flagged by Interzona.")
K.credit(c, TAG, "CANADA_AB_MAR", "Alberta Energy Regulator / Alberta Geological Survey", "Data extracted from Alberta mineral assessment reports, AER/AGS Digital Data 2024-0022, 0023, 0024 and 0026", T[0], T[1], T[2].format("Digital Data 2024-0022, 0023, 0024 and 0026"),
         "Cleared: metadata of each release names the licence; owner confirmed commercial use from the official page 27 Dec 2026", "Typed in from 1954-2022 company reports; the survey warns of transcription and unit errors; method often not stated; check the original report before relying on a value", A)
K.credit(c, TAG, "CANADA_AB_AGS_ROCK", "Alberta Energy Regulator / Alberta Geological Survey", "Inorganic whole-rock geochemistry, AER/AGS Digital Data 2023-0016, 2023-0020, 2025-0001, 2026-0001 and 2026-0002", T[0], T[1], T[2].format("Digital Data 2023-0016, 2023-0020, 2025-0001, 2026-0001 and 2026-0002"),
         "Cleared: metadata of each release names the licence; owner confirmed commercial use from the official page 27 Dec 2026", "Mostly core from oil and gas wells; wells are named in the sample notes, not in the drill hole table", A)
con.commit(); print("LOADED", TAG); con.close()
