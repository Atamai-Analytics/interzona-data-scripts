"""SGS Geochemistry Guide 2025 -> method + analyte rows. Pages are two-page spreads; each half is parsed on its own."""
import re, pymupdf, common as C

PDF = r"D:\Documents\Laboratory Catalogues\SGS Geochemistry Guide 2025.pdf"
LAB = "SGS"
CODE_RE = re.compile(r"^(?:(?:G[A-Z]?(?:/G[A-Z]?)?|TM)_[A-Z0-9]{3,}(?:_[A-Z0-9]+)?|PXRF\d+[A-Z]*|PAAU\d+[A-Z]*)(?:/[A-Z0-9_]+)*\*?$")
UNIT = r"(?:ppm|ppb|%|g/t)"
NUM = r"\d[\d,]*\.?\d*|\.\d+"
LIM_RE = re.compile(rf"(?P<ge>≥|>)?\s*(?P<lo>{NUM})\s*(?P<lu>{UNIT})?\s*(?:[-–]\s*(?P<hi>{NUM})\s*(?P<hu>{UNIT})?)?")
ENTRY_RE = re.compile(rf"(?<![A-Za-z])(?P<el>[A-Z][a-z]?(?:\d?O\d{{0,2}})?(?:[A-Z][a-z]?\d?O\d?)?)\s+(?P<ge>≥|>)?\s*(?P<lo>{NUM})\s*(?P<lu>{UNIT})?\s*(?:[-–]\s*(?P<hi>{NUM})\s*(?P<hu>{UNIT}))?")
WORD_EL = {"copper": "Cu", "gold": "Au", "silver": "Ag", "nickel": "Ni", "cobalt": "Co", "lithium": "Li", "zinc": "Zn",
           "lead": "Pb", "uranium": "U", "iron": "Fe", "manganese": "Mn", "graphit": "C", "carbon": "C", "sulphur": "S",
           "molybdenum": "Mo", "tin": "Sn", "tungsten": "W", "fluorine": "F", "boron": "B", "titanium": "Ti"}


def line_text(ws):
    """Join tokens; no space where tokens touch (keeps Al2O3 together)."""
    out, prev = "", None
    for w in ws:
        if prev is not None and w["x0"] - prev["x1"] > 1.2:
            out += " "
        out += w["t"]
        prev = w
    return out


def expand_codes(tok):
    tok = tok.rstrip("*")
    if tok.startswith("PXRF"):
        return [tok]
    m = re.match(r"^(G[A-Z]?)/(G[A-Z]?)(_.*)$", tok)  # GO/GT_XRF72BX
    if m:
        return [m.group(1) + m.group(3), m.group(2) + m.group(3)]
    m = re.match(r"^(G[A-Z]?_)([A-Z]+\d+V\d+)([A-Z]+\d+V\d+)$", tok)  # slash lost in the PDF text
    if m:
        tok = f"{m.group(1)}{m.group(2)}/{m.group(3)}"
    parts = tok.split("/")
    first = parts[0]
    pref = first.split("_")[0] + "_" if "_" in first else ""
    return [first] + [(p if "_" in p or not pref else pref + p) for p in parts[1:]]


def to_num(s):
    return float(s.replace(",", "")) if s else None


def parse_limit(txt, default_unit=None):
    m = LIM_RE.search(txt or "")
    if not m:
        return None, None, None, None
    lu, hu = m.group("lu"), m.group("hu")
    lu = lu or hu or default_unit
    hu = hu or (lu if m.group("hi") else None)
    return to_num(m.group("lo")), lu, to_num(m.group("hi")), hu


def parse_half(lines, pno, debug=False):
    methods, analytes = [], []
    mode, codes, cols, section, label = None, [], {}, "", ""
    last_row_codes = []

    def add_method(code, desc, title, weight=None):
        methods.append({"lab": LAB, "code": code, "page": pno, "section": title, "subsection": None,
                        "description": desc, "context": title, "weight": weight})

    def add_an(code, el, lo, lu, hi, hu, note=None):
        analytes.append({"lab": LAB, "code": code, "analyte": el, "lo": lo, "lo_unit": lu, "hi": hi, "hi_unit": hu,
                         "page": pno, "note": note})

    for l in lines:
        ws = l["w"]
        txt = line_text(ws)
        toks = [w["t"] for w in ws]
        up = re.sub(r"[^A-Za-z]", "", txt)
        # table header row
        if toks and toks[0].startswith("CODE") and ("LIMIT(S)" in txt or "LIMITS" in txt or "TECHNIQUE" in txt):
            mode = "rows"
            cols = {"code": ws[0]["x0"]}
            for w in ws:
                t = w["t"]
                if t.startswith("ELEMENTS/"): cols.setdefault("lim", w["x0"])
                elif t.startswith("LIMIT") and "lim" in cols: pass
                elif t.startswith("ELEMENT") or t.startswith("ANALYTE"): cols.setdefault("el", w["x0"])
                elif t.startswith("LIMIT"): cols.setdefault("lim", w["x0"])
                elif t.startswith("DESCRIPTION") or t == "TECHNIQUE": cols.setdefault("desc", w["x0"])
                elif t.startswith("MIN"): cols.setdefault("min", w["x0"])
            if "ELEMENTS/" in txt:
                cols["ellim"] = True
            last_row_codes = []
            continue
        if toks and toks[0] == "ANALYTE" and "REPORT" in txt:
            mode = "rep"
            cols = {"an": ws[0]["x0"]}
            for w in ws:
                if w["t"] == "REPORTED" or w["t"] == "REPORTING": cols.setdefault("as", w["x0"])
                elif w["t"] in ("RANGE", "LIMIT(S)", "LIMITS"): cols.setdefault("rng", w["x0"])
            continue
        if mode == "rep" and codes and "as" in cols and "rng" in cols:
            astxt = line_text([w for w in ws if cols["as"] - 3 <= w["x0"] < cols["rng"] - 16])
            rtxt = line_text([w for w in ws if w["x0"] >= cols["rng"] - 16])
            el = astxt.split()[0] if astxt.split() else ""
            if el.startswith("LOI"): el = "LOI"
            if (C.is_analyte(el) or el == "LOI") and re.search(r"\d", rtxt):
                lo, lu, hi, hu = parse_limit(rtxt.replace("-10 -", "-10 to"))
                if el == "LOI" and rtxt.strip().startswith("-"):
                    lo, lu, hi, hu = -abs(lo), "%", hi, "%"
                for c in codes:
                    add_an(c, el, lo, lu, hi, hu, None)
                continue
            if not txt.strip() or txt.startswith("*"):
                mode = None
            continue
        # heading printed without the GE_ prefix, e.g. "ICP21B20 & IMS21B20 AQUA REGIA ..."
        if len(toks) > 3 and re.match(r"^I(?:CP|MS)\d", toks[0]) and toks[1] == "&" and up.isupper():
            toks = ["GE_" + toks[0], "&", "GE_" + toks[2]] + toks[3:]
            txt = " ".join(toks)
        # package heading: starts with a code, upper case
        if toks and CODE_RE.match(toks[0]) and up.isupper() and mode != "rows":
            hc = [t for t in toks if CODE_RE.match(t)]
            if "&" in toks[:4] and len(hc) >= 2:
                codes = [" & ".join(hc[:2])]   # combined package, e.g. GE_ICP40Q12 & GE_IMS40Q12
            else:
                codes = [c for t in hc for c in expand_codes(t)]
            title = re.sub(r"^\S+(?:\s*&\s*\S+)?\s*", "", txt).strip() or label
            for c in codes:
                add_method(c, title, section or label)
            mode = "pkg"
            continue
        if txt.startswith("ELEMENTS AND") or txt.startswith("ELEMENTS/"):
            if mode != "rows":
                mode = "pkg"
            continue
        # section label (upper-case line without a code) ends a table
        if up and up.isupper() and len(up) > 4 and not CODE_RE.match(toks[0]) and not ENTRY_RE.search(txt):
            label = txt.strip()
            if mode == "rows":
                mode = None
            elif mode == "pkg" and not codes:
                mode = None
            continue
        if mode == "pkg" and codes:
            for m in ENTRY_RE.finditer(txt):
                el = m.group("el")
                if not C.is_analyte(el):
                    continue
                lu = m.group("lu") or m.group("hu")
                for c in codes:
                    add_an(c, el, to_num(m.group("lo")), lu, to_num(m.group("hi")), m.group("hu"),
                           "lower limit only (≥)" if m.group("ge") else None)
            continue
        if mode == "rows" and cols:
            def col(a, b):
                x0 = cols.get(a)
                if x0 is None:
                    return ""
                start = lambda k, v: v - 3 if k == "code" else v - 16
                nxt = [start(k, v) for k, v in cols.items() if isinstance(v, float) and v > x0 + 5]
                x1 = min(nxt + [1e9])
                return line_text([w for w in ws if start(a, x0) <= w["x0"] < x1])
            ctext = col("code", None)
            rc = []
            first = ctext.split()[0] if ctext.split() else ""
            if CODE_RE.match(first):
                rc = [c for t in ctext.split() if CODE_RE.match(t) for c in expand_codes(t)]
            eltxt = col("el", None) if "el" in cols else ""
            limtxt = col("lim", None)
            desc = col("desc", None) if "desc" in cols else ""
            wt = col("min", None) if "min" in cols else ""
            if rc:
                last_row_codes = rc
                for c in rc:
                    add_method(c, desc, label, C.weight_of(wt + " g") if wt and re.match(r"[\d.]", wt) else None)
            targets = rc or last_row_codes
            if not targets:
                continue
            if not rc and desc and not ctext.strip():  # wrapped description continues (page paragraphs start in the code column)
                for m_ in methods[::-1]:
                    if m_["code"] in targets:
                        m_["description"] = (m_["description"] + " " + desc).strip()
                        break
            el = None
            if eltxt:
                e = re.match(r"([A-Z][a-z]?\d?(?:O\d?)?)", eltxt.replace(" ", ""))
                el = e.group(1) if e and C.is_analyte(e.group(1)) else None
                if eltxt.startswith("SO") and "4" in eltxt: el = "S"   # sulphate S
                if eltxt.startswith("CO"): el = "C"                    # carbonate C
            elif cols.get("ellim"):
                e = re.match(r"([A-Z][a-z]?)\b", limtxt)
                el = e.group(1) if e and C.is_analyte(e.group(1)) else None
                if "carbon" in limtxt.lower() or "graphitic" in limtxt.lower(): el = "C"
                if el is None:
                    el = next((v for k, v in WORD_EL.items() if k in label.lower()), None)
            else:
                for k, v in WORD_EL.items():
                    if k in label.lower():
                        el = v; break
            if el and limtxt and re.search(r"\d", limtxt):
                lo, lu, hi, hu = parse_limit(limtxt)
                note = "lower limit only (≥)" if "≥" in limtxt else None
                if lo is not None and hi is None and "≥" not in limtxt and lo >= 1000:
                    lo, lu, hi, hu = None, None, lo, lu        # single large value = upper limit (e.g. U 10,000 ppm)
                    note = "upper limit only"
                if lo is not None or hi is not None:
                    for c in targets:
                        add_an(c, el, lo, lu, hi, hu, note)
            continue
    return methods, analytes


def parse_page(page, pno, debug=False):
    toks = C.tokens(page)
    mid = page.rect.width / 2
    M, A = [], []
    for half in (0, 1):
        ws = [w for w in toks if (w["x0"] < mid) == (half == 0)]
        m, a = parse_half(C.lines_of(ws, tol=3.5), pno, debug)
        M += m; A += a
    return M, A


def run():
    d = pymupdf.open(PDF)
    M, A = [], []
    for i, p in enumerate(d):
        m, a = parse_page(p, i + 1)
        M += m; A += a
    return M, A


if __name__ == "__main__":
    import collections
    M, A = run()
    print(len(M), "method rows", len(set(m["code"] for m in M)), "codes;", len(A), "analyte rows")
    for pg in sorted(set(m["page"] for m in M)):
        cs = collections.OrderedDict((m["code"], 0) for m in M if m["page"] == pg)
        for a in A:
            if a["page"] == pg: cs[a["code"]] = cs.get(a["code"], 0) + 1
        print(pg, dict(cs))
