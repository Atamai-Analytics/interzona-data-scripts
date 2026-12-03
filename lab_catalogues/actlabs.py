"""Actlabs 2026 Geochemistry Schedule of Services (EUR) -> method + analyte rows.

Four layouts: grid tables ('Code | Analytes & Ranges (ppm) - TECH'), precious-metal row tables (page 8),
package matrices ('Package | 4B | 4B2-Std ...', pages 14-15) and Code 8 ore tables ('Elements | Detection Limits').
"""
import re, pymupdf, common as C

PDF = r"D:\Documents\Laboratory Catalogues\Actlabs_Geochemistry_Schedule_of_Services_2026-02-24_EUR.pdf"
LAB = "Actlabs"
UNIT = r"(?:ppm|ppb|%|g/t)"
NUM = r"\d[\d,]*\.?\d*|\.\d+"
ENTRY_RE = re.compile(rf"(?<![A-Za-z0-9])(?P<el>(?:[A-Z][a-z]?\d{{0,2}}){{1,2}}O?\d{{0,2}}|AI)\*?\s+(?P<lo>{NUM})\s*(?P<lu>{UNIT})?\s*[-–]\s*(?P<hi>{NUM})\s*(?P<hu>{UNIT})?")
GRID_CODE = re.compile(r"^(?:UT-?\d+(?:-[A-Z]+)?|\d[A-Z]\d?(?:-[A-Za-z]+)?|\d[A-Z]{1,3}\d?)$")


def line_text(ws):
    out, prev = "", None
    for w in ws:
        if prev is not None and w["x0"] - prev["x1"] > 1.2:
            out += " "
        out += w["t"]
        prev = w
    return out


def num(s):
    return float(s.replace(",", "")) if s else None


def fix_el(e):
    e = e.rstrip("*")
    return "Al" if e == "AI" else e


def entries(txt, default_unit):
    out = []
    for m in ENTRY_RE.finditer(txt):
        el = fix_el(m.group("el"))
        if not C.is_analyte(el):
            continue
        hu = m.group("hu") or default_unit
        lu = m.group("lu") or hu
        out.append((el, num(m.group("lo")), lu, num(m.group("hi")), hu))
    return out


def header_unit(txt):
    m = re.search(r"\((ppm|ppb|%|g/t)\)", txt)
    return m.group(1) if m else "ppm"


# ------------------------------------------------------------------ grid tables
def parse_grid(lines, pno):
    M, A = [], []
    heads = [i for i, l in enumerate(lines) if l["w"][0]["t"] == "Code" and any(w["t"] == "Analytes" for w in l["w"])]
    for n, i in enumerate(heads):
        h = lines[i]
        htxt = line_text(h["w"])
        tech = re.sub(r"\s*Price.*$", "", htxt.split(" - ", 1)[1]) if " - " in htxt else ""
        unit = header_unit(htxt)
        codex = h["w"][0]["x0"]
        end = heads[n + 1] if n + 1 < len(heads) else len(lines)
        body, last = [], h["yc"]
        for l in lines[i + 1:end]:
            t = line_text(l["w"])
            if l["yc"] - last > 40 or t.startswith(("•", "*", "Code")) or "Samples" in t:
                break
            body.append(l); last = l["yc"]
        codes = [w["t"] for l in body for w in l["w"] if abs(w["x0"] - codex) < 30 and GRID_CODE.match(w["t"])]
        if not codes:
            continue
        code = codes[0]
        ents = []
        for l in body:
            t = line_text([w for w in l["w"] if not (abs(w["x0"] - codex) < 30 and w["t"] == code) and not w["t"].startswith("€")])
            ents += entries(t, unit)
        M.append({"lab": LAB, "code": code, "page": pno, "section": tech, "subsection": None,
                  "description": tech, "context": tech, "weight": None})
        for e in ents:
            A.append({"lab": LAB, "code": code, "analyte": e[0], "lo": e[1], "lo_unit": e[2], "hi": e[3], "hi_unit": e[4],
                      "page": pno, "note": None})
    return M, A


# ------------------------------------------------------------------ precious metals row tables (page 8)
def parse_pm(lines, pno):
    M, A = [], []
    i = 0
    while i < len(lines):
        l = lines[i]
        ws = l["w"]
        if not (ws[0]["t"] == "Code" and any(w["t"] == "Method" for w in ws)):
            i += 1
            continue
        htxt = line_text(ws)
        unit = "g/t" if "g/t" in htxt else ("ppm" if "(ppm)" in htxt else "ppb")
        cols = {w["t"]: w["x0"] for w in ws}
        el_cols = {w["t"]: (w["x0"] + w["x1"]) / 2 for w in ws if w["t"] in C.ELEMENTS}
        # 'Range' header may sit on the line above with element names below it
        nxt = lines[i + 1] if i + 1 < len(lines) else None
        if nxt and all(w["t"] in C.ELEMENTS for w in nxt["w"]) and len(nxt["w"]) >= 3:
            el_cols = {w["t"]: (w["x0"] + w["x1"]) / 2 for w in nxt["w"]}
            i += 1
        rng_x = next((w["x0"] for w in ws if w["t"] in ("Metric", "Range")), None)
        wt_x = next((w["x0"] for w in ws if w["t"] in ("Sample", "Weight")), None)
        price_x = cols.get("Price", 1e9)
        meth_x = cols["Method"]
        j = i + 1
        while j < len(lines):
            r = {"yc": lines[j]["yc"], "w": [w for w in lines[j]["w"] if w["x0"] < price_x + 45]}
            if not r["w"]:
                j += 1
                continue
            t = line_text(r["w"])
            if t.startswith(("*", "For ", "Use ", "Gold", "Platinum", "Code")) or r["yc"] - lines[j - 1]["yc"] > 40:
                break
            first = r["w"][0]
            code = first["t"].rstrip("*") if first["x0"] < meth_x - 25 and re.match(r"^\d[A-Z]\d?|^8-|^Photon", first["t"]) else None
            if code:
                rest = [w for w in r["w"][1:] if not w["t"].startswith("€")]
                if code == "1A3-Ag":
                    rest = [w for w in rest if w["t"] not in ("(Au,", "Ag)")]
                wt_ws = [w for w in rest if wt_x and wt_x - 25 <= w["x0"] <= wt_x + 45 and re.match(r"^[\d,.]+$", w["t"])]
                wt = num(wt_ws[0]["t"]) if wt_ws else None
                meth = line_text([w for w in rest if w["x0"] < (wt_ws[0]["x0"] if wt_ws else (wt_x or 1e9) - 25)])
                tail = [w for w in rest if w["x0"] > (wt_ws[0]["x1"] if wt_ws else (wt_x or 0) + 45)]
                M.append({"lab": LAB, "code": code, "page": pno, "section": "Precious Metals Analysis", "subsection": None,
                          "description": meth, "context": meth, "weight": wt})
                if el_cols:
                    for w_el, cx in el_cols.items():
                        vt = line_text([w for w in tail if abs((w["x0"] + w["x1"]) / 2 - cx) < 28 and w["x0"] < price_x - 5])
                        m = re.search(rf"({NUM})\*?\s*[-–]\s*({NUM})\s*(g/t)?", vt)
                        if m:
                            A.append({"lab": LAB, "code": code, "analyte": w_el, "lo": num(m.group(1)), "lo_unit": m.group(3) or unit,
                                      "hi": num(m.group(2)), "hi_unit": m.group(3) or unit, "page": pno, "note": None})
                else:
                    rt = line_text([w for w in tail if w["x0"] < price_x - 5])
                    els = re.findall(r"\b(Au|Ag|Pt|Pd|Rh)\b", meth)
                    found = re.findall(rf"({NUM})\s*[-–]\s*({NUM})\s*(ppm|ppb|g/t)?\s*(?:\((Au|Ag)\))?", rt)
                    for k, (lo, hi, u_, e_) in enumerate(found):
                        el = e_ or (els[k] if k < len(els) else (els[0] if els else None))
                        if el:
                            A.append({"lab": LAB, "code": code, "analyte": el, "lo": num(lo), "lo_unit": u_ or unit, "hi": num(hi),
                                      "hi_unit": u_ or unit, "page": pno, "note": None})
            j += 1
        i = j
    return M, A


# ------------------------------------------------------------------ package matrices
VAL_RE = re.compile(rf"^\(?(?P<v>{NUM})\s*(?P<u>%|ppb)?(?P<add>\+\+|\+|‡‡|‡|†)?\)?")


def parse_matrix(lines, pno):
    M, A = [], []
    for i, l in enumerate(lines):
        ws = l["w"]
        if ws[0]["t"] != "Package":
            continue
        # column names: group header tokens separated by gaps
        groups, cur = [], []
        for w in ws[1:]:
            if cur and w["x0"] - cur[-1]["x1"] > 6:
                groups.append(cur); cur = []
            cur.append(w)
        if cur: groups.append(cur)
        groups = [g for g in groups if not g[0]["t"][:1].islower()]
        cols = [("".join(g_["t"] + (" " if k < len(g) - 1 and g[k + 1]["x0"] - g_["x1"] > 1.2 else "") for k, g_ in enumerate(g)).strip(),
                 (g[0]["x0"] + g[-1]["x1"]) / 2) for g in groups]
        xmin, xmax = ws[0]["x0"] - 5, max(c[1] for c in cols) + 40
        names = [c[0] for c in cols]
        for nm in names:
            M.append({"lab": LAB, "code": nm, "page": pno, "section": "Lithogeochemistry and Whole Rock Analysis",
                      "subsection": None, "description": None, "context": None, "weight": None})
        for r in lines[i + 1:]:
            rws = [w for w in r["w"] if xmin <= w["x0"] < xmax]
            if not rws:
                continue
            t0 = rws[0]["t"]
            if "Samples" in line_text(rws) or t0 in ("Add-ons", "Package"):
                break
            # analyte label: tokens left of the first column
            lab_ws = [w for w in rws if w["x1"] < cols[0][1] - 20]
            el = "".join(w["t"] for w in lab_ws).replace("AI", "Al")
            el = "LOI" if el.startswith("LOI") else el
            if not (C.is_analyte(el) or el == "LOI"):
                continue
            for name, cx in cols:
                cell = [w for w in rws if w not in lab_ws and abs((w["x0"] + w["x1"]) / 2 - cx) < 30]
                cell = [w for w in cell if min(cols, key=lambda c: abs(c[1] - (w["x0"] + w["x1"]) / 2))[0] == name]
                vt = line_text(cell).strip()
                if not vt or vt in ("-", ".", "–"):
                    continue
                plain = re.match(rf"^({NUM})\s*(%|ppb)?(?![+‡†)])", vt)
                note = None
                if plain:
                    v, u = num(plain.group(1)), plain.group(2)
                else:
                    m = VAL_RE.match(vt)
                    if not m:
                        continue
                    v, u = num(m.group("v")), m.group("u")
                    note = "only via optional add-on (see footnote)"
                unit = u or ("%" if (C.OXIDE_RE.match(el) and el not in C.ELEMENTS) or el == "LOI" else "ppm")
                A.append({"lab": LAB, "code": name, "analyte": el, "lo": v, "lo_unit": unit, "hi": None, "hi_unit": None,
                          "page": pno, "note": note})
    return M, A


# ------------------------------------------------------------------ Code 8 ore tables
def segments(ws, gap=30):
    out, cur = [], []
    for w in ws:
        if cur and w["x0"] - cur[-1]["x1"] > gap:
            out.append(cur); cur = []
        cur.append(w)
    if cur: out.append(cur)
    return out


ENTRY8 = re.compile(rf"(?<![A-Za-z0-9])((?:[A-Z][a-z]?\d{{0,2}}){{1,2}}O?\d{{0,2}}|LOI)(?:\s*\d{{3,4}}°C)?\s+({NUM})\s*(%|ppm|ppb)?\s*(?:[-–]\s*({NUM})\s*(%|ppm|ppb)?)?")


def parse_code8(lines, pno):
    """Code 8 ore/commodity tables: title bars define boxes; 'Elements | Detection Limits' pairs or 'Parameter' rows."""
    M, A = [], []
    boxes, mode = [], None   # boxes: [code, x0, x1]

    def new(c, desc):
        M.append({"lab": LAB, "code": c, "page": pno, "section": "Ores, Concentrates and Commodities",
                  "subsection": None, "description": desc, "context": desc, "weight": None})

    def add(c, el, lo, lu, hi, hu, note=None):
        A.append({"lab": LAB, "code": c, "analyte": el, "lo": lo, "lo_unit": lu, "hi": hi, "hi_unit": hu, "page": pno, "note": note})

    for k, l in enumerate(lines):
        ws = l["w"]
        t = line_text(ws)
        tws = [w for w in ws if 215 < w["x0"] < 505]
        tt = line_text(tws)
        nxt = line_text([w for w in lines[k + 1]["w"] if 215 < w["x0"] < 505]) if k + 1 < len(lines) else ""
        m = re.search(r"Code\s*8\s*[-:]\s*([A-Za-z][^:€]*?)(?:\s*Price|:|$)", tt)
        if m and not tt.startswith("See"):
            code = "8-" + re.sub(r"\s+", " ", m.group(1)).strip(" -")
            new(code, tt.split("Price")[0].strip()); boxes = [[code, 0, 1e9]]; mode = None
            r_ = re.search(rf"\(({NUM})%?\s*[-–]\s*({NUM})%\s*(U3O8)\)", tt)
            if r_:
                add(code, "U3O8", num(r_.group(1)), "%", num(r_.group(2)), "%")
            elif re.search(r"\(>\s*10%\s*U3O8\)", tt):
                add(code, "U3O8", 10.0, "%", None, None, "applies above 10% U3O8")
            continue
        if t.startswith("Major and Trace Elements on ash"):
            boxes = [["8-Coal ash", 0, 1e9]]; new("8-Coal ash", t.split("Price")[0].strip()); mode = None
            continue
        tt2 = tt.split("Price")[0].strip()
        if nxt.startswith("Elements") and tws and not re.search(r"\d|:", tt2) and not tt.startswith("For"):
            segs = segments([w for w in tws if w["x0"] < (next((x["x0"] for x in tws if x["t"].startswith("Price")), 1e9))])
            boxes = []
            for n_, sg in enumerate(segs):
                c = "8-" + line_text(sg).strip()
                lo_x = (segs[n_ - 1][-1]["x1"] + sg[0]["x0"]) / 2 if n_ else 0
                hi_x = (sg[-1]["x1"] + segs[n_ + 1][0]["x0"]) / 2 if n_ + 1 < len(segs) else 1e9
                boxes.append([c, lo_x, hi_x]); new(c, line_text(sg).strip())
            mode = None
            continue
        if t.startswith("Elements") or tt.startswith("Elements"):
            mode = "pairs"; continue
        if tt.startswith("Parameter"):
            mode = "param"; continue
        if not boxes:
            continue
        if mode == "param":
            pm = re.match(rf"^([A-Z][a-z]?\d?O?\d?)\s*[-–]?\s*(.*?)\s+({NUM})\s*(%|ppm|ppb)(?:\s|$)", tt)
            if pm and C.is_analyte(pm.group(1)):
                sub = f"{boxes[0][0]} / {pm.group(1)} {pm.group(2)}".strip()
                new(sub, f"{pm.group(1)} {pm.group(2)}".strip())
                add(sub, pm.group(1), num(pm.group(3)), pm.group(4), None, None)
            continue
        for code, x0, x1 in boxes:
            bt = line_text([w for w in ws if x0 <= (w["x0"] + w["x1"]) / 2 < x1])
            for mm in ENTRY8.finditer(bt):
                el = mm.group(1)
                if not (C.is_analyte(el) or el == "LOI"):
                    continue
                unit = mm.group(5) or mm.group(3) or ("%" if (C.OXIDE_RE.match(el) and el not in C.ELEMENTS) or el == "LOI" else "ppm")
                add(code, el, num(mm.group(2)), mm.group(3) or unit, num(mm.group(4)), unit if mm.group(4) else None)
    return M, A


MANUAL = [("1A6-50", "Au", 0.02, "ppb", 1000, "ppb"), ("1A3-Ag", "Au", 0.03, "g/t", 10000, "g/t"),
          ("1A3-Ag", "Ag", 3, "g/t", 10000, "g/t")]
PHOTON = [("PhotonAssay", "PhotonAssay, 500 g", 500, 0.03, 350), ("PhotonAssay Overrange", "PhotonAssay overrange, 500 g", 500, 1, 3500)]


def run():
    d = pymupdf.open(PDF)
    M, A = [], []
    for i, p in enumerate(d):
        pno = i + 1
        lines = C.lines_of(C.tokens(p))
        for fn, pages in ((parse_grid, range(9, 17)), (parse_pm, (8,)), (parse_matrix, (14, 15)), (parse_code8, range(30, 36))):
            if pno in pages:
                m, a = fn(lines, pno)
                M += m; A += a
    for code, el, lo, lu, hi, hu in MANUAL:
        A.append({"lab": LAB, "code": code, "analyte": el, "lo": lo, "lo_unit": lu, "hi": hi, "hi_unit": hu,
                  "page": 8, "note": "transcribed from page (range wraps over two lines)"})
    for code, desc, wt, lo, hi in PHOTON:
        M.append({"lab": LAB, "code": code, "page": 8, "section": "Precious Metals Analysis", "subsection": None,
                  "description": desc, "context": desc, "weight": wt})
        A.append({"lab": LAB, "code": code, "analyte": "Au", "lo": lo, "lo_unit": "ppm", "hi": hi, "hi_unit": "ppm",
                  "page": 8, "note": "transcribed from page (small side table)"})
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
