"""Bureau Veritas 2025 schedule -> method + analyte rows."""
import re, pymupdf, common as C

PDF = r"D:\Documents\Laboratory Catalogues\BVNA - Geochemistry_USD_Fee Schedule 2025_2.28.25.pdf"
LAB = "Bureau Veritas"
CODE_RE = re.compile(r"^[A-Z]{2,5}\d{1,3}[A-Za-z0-9-]*\*?$")
GAP = 15


def headers(lines):
    out = []
    for l in lines:
        ws = l["w"]
        codes = [w for w in ws if w["t"] == "CODE"]
        if not codes or not any(w["t"] == "DETECTION" for w in ws):
            continue
        for i, c in enumerate(codes):
            xend = codes[i + 1]["x0"] - 5 if i + 1 < len(codes) else 10_000
            seg = [w for w in ws if c["x0"] - 2 <= w["x0"] < xend]
            h = {"code": c["x0"], "groups": [], "y": l["yc"]}
            for w in seg:
                if w["t"] == "ELEMENT":
                    h["groups"].append({"el": w["x0"]})
                elif w["t"] == "DETECTION":
                    if not h["groups"] or "dl" in h["groups"][-1]:
                        h["groups"].append({"el": None})
                    h["groups"][-1]["dl"] = w["x0"]
                elif w["t"] == "UPPER" and h["groups"]:
                    h["groups"][-1]["ul"] = w["x0"]
                elif w["t"] == "DESCRIPTION":
                    h["desc"] = w["x0"]
                elif w["t"] == "USD":
                    h["usd"] = w["x0"]
            h["x0"] = c["x0"] - 4
            h["x1"] = min(h.get("usd", xend - 50) + 45, xend)
            # each group ends where the next group / description / price starts
            tail = h["desc"] if h.get("desc", 0) > (h["groups"][-1].get("ul", 0) if h["groups"] else 0) else h.get("usd", h["x1"])
            bounds = [g["el"] if g["el"] is not None else g["dl"] for g in h["groups"][1:]] + [tail]
            for g, b in zip(h["groups"], bounds):
                g["end"] = b
            out.append(h)
    return out


def context_above(lines, h):
    above = [l for l in lines if l["yc"] < h["y"] - 2]
    head, para = None, []
    for l in reversed(above):
        ws = [w for w in l["w"] if h["x0"] - 5 <= w["x0"] < h["x1"]]
        if not ws:
            continue
        txt = " ".join(w["t"] for w in ws)
        if txt.startswith("CODE"):
            break
        if txt.isupper() and len(txt) > 3 and not re.search(r"\d", txt):
            head = txt
            break
        para.insert(0, txt)
    return head, " ".join(para)


def row_of(ws, h):
    first = ws[0]
    first_col = h["groups"][0]["el"] if h["groups"] and h["groups"][0]["el"] is not None else h["groups"][0]["dl"]
    code = None
    if first["x0"] < first_col - 3:
        if CODE_RE.match(first["t"]):
            code = first["t"].rstrip("*")
        elif first["t"] == "+" and len(ws) > 1:
            code = "+" + ws[1]["t"]
    els = []
    for g in h["groups"]:
        if g["el"] is None:
            continue
        cand = [w for w in ws if g["el"] - 4 <= w["x0"] < g["dl"] - 3]
        el = C.join_analyte(cand)
        if not el and cand and SPECIES.match(cand[0]["t"]):
            el = cand[0]["t"].rstrip("*")
        if el:
            dl = " ".join(w["t"] for w in ws if g["dl"] - 3 <= w["x0"] < g.get("ul", g["end"]) - 3)
            ul = " ".join(w["t"] for w in ws if "ul" in g and g["ul"] - 3 <= w["x0"] < g["end"] - 3)
            els.append({"el": el, "dl": dl, "ul": ul})
    used = set()
    if els:
        dx = h.get("desc", 10_000)
        desc = " ".join(w["t"] for w in ws if w["x0"] >= dx - 3 and not w["t"].startswith("$"))
    else:
        skip = 2 if code and code.startswith("+") else (1 if code else 0)
        desc = " ".join(w["t"] for w in ws[skip:] if not w["t"].startswith("$"))
    return code, els, desc


# rows whose analyte cannot be read from a single description line
DESC_OVERRIDES = {
    "TC000": [("C", "0.02 %", "100 %"), ("S", "0.02 %", "20 %")],
    "TC000-C": [("C", "0.02 %", "100 %")],
    "TC000-S": [("S", "0.02 %", "20 %")],
    "TC005-GRA": [("C", "0.02 %", "20 %")],      # graphitic C
    "TC005-ORG": [("C", "0.02 %", "100 %")],     # organic C
    "TC906": [("C", "0.01 %", "100 %")],         # inorganic C
    "TC008-SO4": [("S", "0.05 %", "100 %")],     # sulphate S
    "TC008-S-": [("S", "0.05 %", "100 %")],      # sulphide S
    "TC508": [("S", "0.05 %", "100 %")],         # sulphate S, gravimetric
    "TC901": [("S", "0.01 %", "14 %")],          # elemental S
    "GC841": [("F", "0.01 %", "15 %")],
    "GC204": [("Ge", "1 ppm", "2000 ppm"), ("Ga", "1 ppm", "2000 ppm")],
    "GC304": [("Ge", "0.01 %", "100 %"), ("Ga", "0.01 %", "100 %")],
    "GC923": [("Pb", "0.01 %", "10 %"), ("Zn", "0.01 %", "10 %")],
    "GC410": [("Ni", "0.001 %", "100 %")],       # NiS: sulphide nickel
    "GC519": [("SiO2", "0.1 %", "100 %")],
    "GC806": [("FeO", "0.2 %", "100 %")],
}
SPECIES = re.compile(r"^(Cu)(S|SH|CN|SAP|Res)\*?$")


def parse_desc_table(lines, h, ybot, pno, title, para):
    methods, analytes = [], []
    for l in lines:
        if not (h["y"] + 2 < l["yc"] < ybot - 2):
            continue
        ws = [w for w in l["w"] if h["x0"] <= w["x0"] < h["x1"]]
        if not ws or not CODE_RE.match(ws[0]["t"]):
            continue
        code = ws[0]["t"].rstrip("*")
        g = h["groups"][0]
        dl = " ".join(w["t"] for w in ws if g["dl"] - 3 <= w["x0"] < g.get("ul", g["end"]) - 3)
        ul = " ".join(w["t"] for w in ws if "ul" in g and g["ul"] - 3 <= w["x0"] < g["end"] - 3)
        desc = " ".join(w["t"] for w in ws[1:] if h["desc"] - 3 <= w["x0"] < g["dl"] - 3)
        methods.append({"lab": LAB, "code": code, "page": pno, "section": title, "subsection": None,
                        "description": desc, "context": para})
        if code in DESC_OVERRIDES:
            items = DESC_OVERRIDES[code]
        else:
            m = re.match(r"^(?:Trace\s+)?([A-Z][a-z]?(?:\d?O\d?)?)(?![a-z])", desc)
            items = [(m.group(1), dl, ul)] if m and C.is_analyte(m.group(1)) and C.parse_value(dl)[0] is not None else []
        for el, a, b in items:
            analytes.append({"lab": LAB, "code": code, "analyte": el, "dl_raw": a, "ul_raw": b, "page": pno})
    return methods, analytes


def parse_page(page, pno, debug=False):
    lines = C.lines_of(C.tokens(page), tol=4.2)
    hs = headers(lines)
    methods, analytes = [], []
    for h in hs:
        if h["groups"] and h["groups"][0]["el"] is None and "desc" in h:
            nxt = [g["y"] for g in hs if g is not h and g["y"] > h["y"] and g["x0"] < h["x1"] and g["x1"] > h["x0"]]
            title, para = context_above(lines, h)
            m, a = parse_desc_table(lines, h, min(nxt) if nxt else 10_000, pno, title, para)
            methods += m; analytes += a
            continue
        nxt = [g["y"] for g in hs if g is not h and g["y"] > h["y"] and g["x0"] < h["x1"] and g["x1"] > h["x0"]]
        ybot = min(nxt) if nxt else 10_000
        title, para = context_above(lines, h)
        rows, sub = [], None
        for l in lines:
            if not (h["y"] + 2 < l["yc"] < ybot - 2):
                continue
            ws = [w for w in l["w"] if h["x0"] <= w["x0"] < h["x1"]]
            if not ws:
                continue
            code, els, desc = row_of(ws, h)
            if not code and not els:
                txt = " ".join(w["t"] for w in ws)
                if len(ws) <= 2 and txt.isupper() and not txt.startswith("$"):
                    sub = txt
                    rows.append({"yc": l["yc"], "kind": "sub"})
                continue
            rows.append({"yc": l["yc"], "kind": "row", "code": code, "els": els, "desc": desc, "sub": sub})
        clusters, cur, last = [], [], None
        for r in rows:
            trailing_code = (r["kind"] == "row" and r["code"] and not r["els"] and cur and cur[-1]["els"]
                             and not cur[-1]["code"] and r["yc"] - last >= 9)
            if r["kind"] == "sub" or trailing_code or (last is not None and r["yc"] - last > GAP):
                if cur: clusters.append(cur)
                cur, last = [], None
                if r["kind"] == "sub":
                    continue
            cur.append(r); last = r["yc"]
        if cur: clusters.append(cur)
        pending, prev_had_els, seen_codes = [], False, {}
        for cl in clusters:
            codes = [r for r in cl if r["code"]]
            ers = [r for r in cl if r["els"]]
            if debug:
                print(pno, [r["code"] for r in codes], [e["el"] for r in ers for e in r["els"]][:6])
            if codes and not ers:
                for c in codes:
                    seen_codes.setdefault(c["code"], (c, title, para))
                pending = codes if prev_had_els or not pending else pending + codes
                prev_had_els = False
                continue
            if not ers:
                continue
            if codes and all(r["els"] for r in codes) and len(codes) == len(ers):
                pairs = [([r], r["els"]) for r in codes]
            else:
                targets = codes if codes else pending
                if len(targets) > 1 and any(not t["code"].endswith("-X") for t in targets):
                    targets = [t for t in targets if not t["code"].endswith("-X")]
                pairs = [(targets, [e for r in ers for e in r["els"]])]
            for cs, es in pairs:
                for c in cs:
                    methods.append({"lab": LAB, "code": c["code"], "page": pno, "section": title,
                                    "subsection": c["sub"], "description": c["desc"], "context": para})
                    for e in es:
                        analytes.append({"lab": LAB, "code": c["code"], "analyte": e["el"],
                                         "dl_raw": e["dl"], "ul_raw": e["ul"], "page": pno})
            if codes:
                pending = codes
            prev_had_els = True
        emitted = {m["code"] for m in methods}
        for code, (c, t, pa) in seen_codes.items():
            if code not in emitted:
                methods.append({"lab": LAB, "code": code, "page": pno, "section": t, "subsection": c["sub"],
                                "description": c["desc"], "context": pa})
    return methods, analytes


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
        cs = collections.OrderedDict()
        for a in A:
            if a["page"] == pg: cs.setdefault(a["code"], []).append(a["analyte"])
        print(pg, {k: len(v) for k, v in cs.items()})
