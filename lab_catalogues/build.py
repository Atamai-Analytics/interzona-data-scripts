"""Build Lab Method / Lab Method Analyte pilot workbook from the BV and ALS catalogues.

Usage: python build.py <output.xlsx>
"""
import re, sys, collections
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
import common as C, bv, als, sgs, actlabs, msa

SOURCES = {
    "Bureau Veritas": ("Bureau Veritas Minerals - Geochemistry Schedule of Services & Fees 2025 (USD, North America), dated 28 Feb 2025",
                       "BVNA - Geochemistry_USD_Fee Schedule 2025_2.28.25.pdf"),
    "ALS": ("ALS Geochemistry - Schedule of Services & Fees 2025 (CAD)", "ALS Geochemistry Fee Schedule CAD 2025.pdf"),
    "SGS": ("SGS Geochemistry Guide 2025", "SGS Geochemistry Guide 2025.pdf"),
    "Actlabs": ("Actlabs - Geochemistry Schedule of Services & Fees 2026 (EUR), dated 24 Feb 2026",
                "Actlabs_Geochemistry_Schedule_of_Services_2026-02-24_EUR.pdf"),
    "MSALABS": ("MSALABS - Schedule of Services 2025 (Capability Schedule, March 2025)", "MSALABS_CapabilitySchedule_MARCH-2025.pdf"),
}
# code fixes where the PDF text breaks a code
CODE_FIX = {("SGS", "GE_FAM50V10FAM50"): ["GE_FAM50V10", "GE_FAM50V5"], ("SGS", "GE_V5"): [],
            ("SGS", "GO_XRF"): ["GO_XRF71UTH"], ("SGS", "GO_EDX"): ["GO_EDX71UTH"]}
# packages defined as another code plus an add-on list (catalogue lists only the extra elements)
UNION = {("Actlabs", "UT2"): "UT2-M", ("Actlabs", "UT6"): "UT6-M"}
# package codes whose descriptions name elements in passing; they have no element table of their own
PACKAGE_ONLY = {"MS91-PKG", "UEXP-PKG01", "Li-BrPKG", "Cu-PKG06LI"}
REE = {"La", "Ce", "Pr", "Nd", "Sm", "Eu", "Gd", "Tb", "Dy", "Ho", "Er", "Tm", "Yb", "Lu", "Y"}


def is_oxide(a):
    return a not in C.ELEMENTS and C.OXIDE_RE.match(a) is not None


def norm_value(v, unit, analyte):
    """Return value in ppm for elements, wt% for oxides/LOI (as Lithosurfer stores concentrations)."""
    if v is None or unit is None:
        return None
    if is_oxide(analyte) or analyte == "LOI":
        return {"%": v, "ppm": v / 10000, "ppb": v / 1e7, "g/t": v / 10000}.get(unit)
    return {"%": v * 10000, "ppm": v, "ppb": v / 1000, "g/t": v}.get(unit)


def split_range(raw, hint):
    """'0.01-50%' / '0.5-100' / '10ppm-1%' / '0.02-250ppb' -> (lo, lo_unit, hi, hi_unit)."""
    if not raw:
        return None, None, None, None
    raw = raw.replace(" ", "").lstrip("<>")
    parts = raw.split("-")
    vals = []
    for p in parts:
        m = re.fullmatch(r"(\d*\.?\d+)(%|ppb|ppm|g/t)?", p)
        if not m:
            return None, None, None, None
        vals.append((float(m.group(1)), m.group(2)))
    unit_last = vals[-1][1] or (hint if hint in ("ppm", "ppb", "%") else None)
    lo = (vals[0][0], vals[0][1] or unit_last)
    hi = (vals[1][0], vals[1][1] or unit_last) if len(vals) > 1 else (None, None)
    return lo[0], lo[1], hi[0], hi[1]


def classify(texts):
    dig = cat = tech = None
    for t in texts:
        if t and not dig:
            dig, cat = C.digestion_of(t)
        if t and not tech:
            tech = C.technique_of(t)
    return dig, cat, tech


def quant_level(code, text):
    t = (text or "").lower()
    if re.search(r"ultra.?trace|super.?trace", t): return "Ultra-trace"
    if re.search(r"ore grade|over.?limit|high grade|-og\d|og\d\d", t + " " + code.lower()): return "Ore grade"
    if re.search(r"\btrace\b", t): return "Trace"
    return None


def build():
    bm, ba = bv.run()
    am, aa = als.run()
    methods, analytes = [], []
    # ---------------- Bureau Veritas ----------------
    addon_parent = {29: "AQ250/AQ251/AQ252", 35: "VG101/VG105", 43: "LA001"}
    for m in bm:
        m = dict(m)
        if m["code"].startswith("+"):
            m["code"] = f'{m["code"]} [add-on to {addon_parent.get(m["page"], "?")}]'
        methods.append(m)
    for a in ba:
        a = dict(a)
        if a["code"].startswith("+"):
            a["code"] = f'{a["code"]} [add-on to {addon_parent.get(a["page"], "?")}]'
        lo, lu = C.parse_value(a["dl_raw"]) if a["dl_raw"] else (None, None)
        hi, hu = C.parse_value(a["ul_raw"]) if a["ul_raw"] else (None, None)
        note = None
        sp = re.match(r"^Cu(S|SH|CN|SAP|Res)$", a["analyte"])
        if sp:
            note = {"S": "acid-soluble Cu (citric acid leach)", "SH": "sulphuric-acid-soluble Cu", "CN": "cyanide-soluble Cu",
                    "SAP": "ferric-sulphate-soluble Cu", "Res": "residual Cu (calculated)"}[sp.group(1)]
            a["analyte"] = "Cu"
        analytes.append({**a, "lo": lo, "lo_unit": lu, "hi": hi, "hi_unit": hu, "note": note})
    # BV '-EXT' packages list only the extra elements: add the base method's elements
    base = collections.defaultdict(list)
    for a in analytes:
        base[a["code"]].append(a)
    for code in list(base):
        if code.endswith("-EXT") and code[:-4] in base:
            have = {x["analyte"] for x in base[code]}
            for x in base[code[:-4]]:
                if x["analyte"] not in have:
                    analytes.append({**x, "code": code, "note": f"from base method {code[:-4]}"})
    # ---------------- SGS, Actlabs, MSALABS (parsers return limits already split) ----------------
    for mod in (sgs, actlabs, msa):
        mm, aa_ = mod.run()
        for m in mm:
            for c in CODE_FIX.get((m["lab"], m["code"]), [m["code"]]):
                methods.append({**m, "code": c})
        for a in aa_:
            for c in CODE_FIX.get((a["lab"], a["code"]), [a["code"]]):
                lu = "g/t" if (a["lo_unit"] or "").lower() == "g/t" else a["lo_unit"]
                hu = "g/t" if (a["hi_unit"] or "").lower() == "g/t" else a["hi_unit"]
                analytes.append({**a, "code": c, "lo_unit": lu, "hi_unit": hu, "unit_hint": lu or hu})
    for (lab, code), base_code in UNION.items():
        have = {a["analyte"] for a in analytes if a["lab"] == lab and a["code"] == code}
        for a in [a for a in analytes if a["lab"] == lab and a["code"] == base_code]:
            if a["analyte"] not in have:
                analytes.append({**a, "code": code, "note": f"from base method {base_code}"})
    # ---------------- ALS ----------------
    for m in am:
        methods.append(dict(m))
    for a in aa:
        lo, lu, hi, hu = split_range(a["range_raw"], a["unit_hint"])
        if a["dl_only"] and hi is not None and lo is not None and a["range_raw"] and "-" not in a["range_raw"]:
            hi, hu = None, None
        el = a["analyte"]
        if a["code"] == "ME-XRF30" and el == "Y":
            el = "Y2O3"
        analytes.append({**a, "analyte": el, "lo": lo, "lo_unit": lu, "hi": hi, "hi_unit": hu, "note": None})
    return methods, analytes


FINISH = {"aas": "AAS", "gravimetric": "Gravimetric", "icp-oes": "ICP-OES", "icp-es": "ICP-OES", "icp-ms": "ICP-MS"}


def post_fix(lab, code, desc, wt, tech):
    """Fixes for rows where one catalogue line serves several codes or several finishes."""
    # '30/50 g' shared by e.g. GE_FAA30V5 / GE_FAA50V5: take the weight named in the code
    m = re.search(r"(\d+)/(\d+)\s?g\b", desc or "")
    if m:
        a, b = m.group(1), m.group(2)
        in_code = lambda n: re.search(rf"(?<!\d){n}(?!\d)", code.split("_", 1)[-1])
        wt = float(b) if in_code(b) else float(a) if in_code(a) else wt
    # merged description cell listing several sample sizes ('30g sample 50g sample'): keep this code's
    sizes = re.findall(r"(\d+(?:\.\d+)?)\s?g sample", desc or "")
    if len(sizes) > 1 and wt is not None:
        desc = re.sub(r"\s*\d+(?:\.\d+)?\s?g sample", "", desc).strip()
        desc = f"{desc} {wt:g}g sample".strip()
    # one finish per analyte, e.g. 'AAS finish (Au), gravimetric finish (Ag)'
    per = re.findall(r"(AAS|gravimetric|ICP-OES|ICP-ES|ICP-MS)\s+finish\s*\(([A-Z][a-z]?(?:,\s*[A-Z][a-z]?)*)\)", desc or "", re.I)
    if len(per) > 1:
        tech = "; ".join(f"{FINISH[f.lower()]} ({e})" for f, e in per)
    if re.search(r"_ICP.*&.*_IMS", code):
        tech = "ICP-OES/ICP-MS"
    if re.search(r"AAS/ICP-ES", desc or ""):
        tech = "AAS/ICP-OES"
    return desc, wt, tech


def finalise(methods, analytes):
    # one method row per (lab, code): keep the catalogue page where it has most analytes
    n = collections.Counter((a["lab"], a["code"], a["page"]) for a in analytes)
    best = {}
    for m in methods:
        k = (m["lab"], m["code"])
        score = (n[(m["lab"], m["code"], m["page"])], -m["page"])
        if k not in best or score > best[k][0]:
            best[k] = (score, m)
    rows_m = []
    for (lab, code), (_, m) in best.items():
        desc = (m.get("description") or "").strip()
        cell = (m.get("cell") or "").strip()
        texts = [desc, cell, m.get("subsection"), m.get("section"), m.get("context")]
        dig, cat, tech = classify(texts[:4])  # description, cell, sub-heading, section title
        src = "catalogue text"
        cd, cc, ct = C.from_code(lab, code)
        inferred = []
        if not dig and cd:
            dig, cat = cd, cc; inferred.append("digestion")
        if not tech and ct:
            tech = ct; inferred.append("technique")
        if not dig or not tech:
            d2, c2, t2 = classify([m.get("context")])
            if not dig and d2 and tech not in ("Combustion (IR)", "Gravimetric (TGA)", "IRMS", "FTIR", "Calculation"):
                dig, cat = d2, c2; inferred.append("digestion (section text)")
            if not tech and t2: tech = t2; inferred.append("technique (section text)")
        wt = m.get("weight")
        for t in (desc, cell):
            if t and wt is None:
                wt = C.weight_of(t)
        flags = []
        if inferred:
            flags.append("inferred from code convention/section: " + ", ".join(inferred))
        if code in PACKAGE_ONLY or (re.search(r"package|pkg|combin|includ.*\(.*\+", desc + " " + code, re.I) and not n[(lab, code, m["page"])]):
            flags.append("package of other methods (no own element list)")
        if m.get("variant"):
            flags.append("variant of the method above in the catalogue (see footnote)")
        desc, wt, tech = post_fix(lab, code, desc, wt, tech)
        rows_m.append({"lab": lab, "code": code, "description": desc or None, "section": m.get("section"),
                       "digestion": dig, "digestion_category": cat, "technique": tech,
                       "quantitation_level": quant_level(code, " ".join(t for t in texts[:4] if t)),
                       "weight_g": wt, "page": m["page"], "flags": "; ".join(flags) or None})
    # analytes: one row per (lab, code, analyte), from the method's chosen page where possible
    chosen = {(r["lab"], r["code"]): r["page"] for r in rows_m}
    seen, rows_a = set(), []
    for a in sorted(analytes, key=lambda a: (a["page"] != chosen.get((a["lab"], a["code"])), a["lo"] is None, a["hi"] is None)):
        if a["code"] in PACKAGE_ONLY or "ISTP" in a["code"] or a["code"].startswith("FTIR"):
            continue
        k = (a["lab"], a["code"], a["analyte"])
        if k in seen:
            continue
        seen.add(k)
        el = a["analyte"]
        unit = a["lo_unit"] or a["hi_unit"]
        flags = []
        if a["lab"] == "Bureau Veritas" and a["code"].startswith("+XRF") and el in ("Al2O3", "Cl"):
            a = {**a, "note": "catalogue prints " + ("AI2O3" if el == "Al2O3" else "CI")}
        if a["lo"] is None:
            flags.append("no lower limit read")
        if a["lo_unit"] not in (None, "ppm", "ppb", "%", "g/t") or (a["lab"] == "ALS" and a.get("unit_hint") not in ("ppm", "ppb", "%"))                 or (a["lo"] is not None and a["lo_unit"] is None):
            flags.append(f"unit {a.get('unit_hint')} (solution/water method)")
        if a["lo"] is not None and a["hi"] is not None and norm_value(a["lo"], a["lo_unit"], el) and norm_value(a["hi"], a["hi_unit"], el) \
                and norm_value(a["lo"], a["lo_unit"], el) >= norm_value(a["hi"], a["hi_unit"], el):
            flags.append("lower >= upper")
        rows_a.append({"lab": a["lab"], "code": a["code"], "analyte": el,
                       "kind": "oxide" if is_oxide(el) else ("LOI" if el == "LOI" else "element"),
                       "lo": a["lo"], "lo_unit": a["lo_unit"], "hi": a["hi"], "hi_unit": a["hi_unit"],
                       "lo_std": norm_value(a["lo"], a["lo_unit"], el), "hi_std": norm_value(a["hi"], a["hi_unit"], el),
                       "std_unit": "wt%" if (is_oxide(el) or el == "LOI") else "ppm",
                       "page": a["page"], "note": a.get("note"), "flags": "; ".join(flags) or None})
    rows_m.sort(key=lambda r: (r["lab"], r["code"]))
    rows_a.sort(key=lambda r: (r["lab"], r["code"], r["kind"] != "element", r["analyte"]))
    return rows_m, rows_a


def write(path, rows_m, rows_a):
    wb = openpyxl.Workbook()
    hdr_font, hdr_fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="2F4F6F")

    def sheet(ws, cols, rows):
        ws.append([c[0] for c in cols])
        for c in ws[1]:
            c.font, c.fill = hdr_font, hdr_fill
            c.alignment = Alignment(wrap_text=True, vertical="top")
        for r in rows:
            ws.append([ILLEGAL_CHARACTERS_RE.sub("", v) if isinstance(v, str) else v for v in (r.get(c[1]) for c in cols)])
        for i, c in enumerate(cols, 1):
            ws.column_dimensions[get_column_letter(i)].width = c[2]
        ws.freeze_panes = "C2"
        ws.auto_filter.ref = ws.dimensions

    ws = wb.active; ws.title = "Read me"
    counts = collections.Counter(r["lab"] for r in rows_m)
    acounts = collections.Counter(r["lab"] for r in rows_a)
    notes = [
        ["Lab method catalogue tables: Bureau Veritas, ALS, SGS, Actlabs, MSALABS"],
        [],
        ["Purpose", "Sample of laboratory method metadata tabulated from lab catalogues, laid out as the proposed Lithosurfer "
                    "'Lab Method' and 'Lab Method Analyte' tables."],
        ["Sources"] + [f"{lab}: {SOURCES[lab][0]}" for lab in SOURCES],
        ["Coverage", "; ".join(f"{lab}: {counts[lab]} method codes, {acounts[lab]} method-analyte rows" for lab in SOURCES)
                     + ". Geochemistry methods with published limits; sample preparation codes and prices are not included."],
        ["Lab notes", "SGS: limits marked '>=' in the guide have a lower limit only. Actlabs: lithogeochemistry packages (4B, 4 Litho, "
                      "4E ...) list detection limits only; values shown in brackets in the catalogue are available only through an "
                      "optional add-on (marked in Note). Actlabs Code 8 sub-methods are named '8-<commodity> / <analyte> <method>'. "
                      "A few rows whose ranges wrap over two lines were transcribed by hand (marked in Note)."],
        ["Limits", "Lower/upper limits are given as printed (value + unit) and converted to the Lithosurfer storage units: "
                   "ppm for elements, wt% for oxides and LOI. Catalogue limits are nominal; labs note they can vary by site."],
        ["Current only", "These are the 2025 catalogues. Limits for historical certificates may differ; a method version "
                         "(effective-from date) would hold each catalogue year."],
        ["Digestion / technique", "Derived from the method description and catalogue section heading using plain names "
                                  "(e.g. Four-Acid Digest / Near-total, ICP-OES). They still need mapping to the vocabularies "
                                  "agreed with Lithodat."],
        ["Packages", "Codes that only combine other methods (e.g. BV LF200, ALS ME-4ACD81 inside complete packages) have no element "
                     "list of their own. BV '-EXT' extended packages include the base method's elements (marked in Note)."],
        ["Codes", "ALS codes are given with hyphens (the catalogue prints a few with underscores, e.g. ME_XRF26 = ME-XRF26). "
                  "BV add-ons (+REE, +PGM, +ISO, +XRF) are named with the methods they attach to."],
        ["Flags", "Rows marked in the Flags column need a manual look (e.g. no limit read, solution units, variants)."],
        ["Method", "Extracted by script from the PDF text layer (word positions + table rules), then spot-checked against the page "
                   "images. Page = PDF page number in the source file."],
    ]
    for r in notes:
        ws.append(r)
    ws["A1"].font = Font(bold=True, size=14)
    ws.column_dimensions["A"].width = 22; ws.column_dimensions["B"].width = 120
    for row in ws.iter_rows(min_row=3):
        row[0].font = Font(bold=True)
        for c in row[1:]:
            c.alignment = Alignment(wrap_text=True, vertical="top")

    sheet(wb.create_sheet("Lab Method"), [
        ("Laboratory", "lab", 15), ("Method code", "code", 26), ("Description", "description", 50),
        ("Catalogue section", "section", 34), ("Digestion method", "digestion", 24), ("Digestion category", "digestion_category", 14),
        ("Analytical technique", "technique", 18), ("Quantitation level", "quantitation_level", 13), ("Sample weight (g)", "weight_g", 10),
        ("Source page", "page", 8), ("Flags", "flags", 40)], rows_m)
    sheet(wb.create_sheet("Lab Method Analyte"), [
        ("Laboratory", "lab", 15), ("Method code", "code", 26), ("Analyte", "analyte", 9), ("Kind", "kind", 9),
        ("Lower limit (as printed)", "lo", 11), ("Unit", "lo_unit", 7), ("Upper limit (as printed)", "hi", 11), ("Unit ", "hi_unit", 7),
        ("Lower limit (std)", "lo_std", 12), ("Upper limit (std)", "hi_std", 12), ("Std unit", "std_unit", 8),
        ("Source page", "page", 8), ("Note", "note", 30), ("Flags", "flags", 34)], rows_a)
    wb.save(path)


if __name__ == "__main__":
    M, A = build()
    rm, ra = finalise(M, A)
    write(sys.argv[1], rm, ra)
    print(len(rm), "methods,", len(ra), "method-analyte rows")
    print(collections.Counter(r["lab"] for r in rm), collections.Counter(r["lab"] for r in ra))
    print("flagged methods", sum(1 for r in rm if r["flags"]), "flagged analytes", sum(1 for r in ra if r["flags"]))
    print("no digestion", sum(1 for r in rm if not r["digestion"]), "no technique", sum(1 for r in rm if not r["technique"]))
