"""MSALABS Capability Schedule March 2025 -> method + analyte rows.

Grid tables: 'DETECTION RANGE (PPM UNLESS OTHERWISE NOTED) | CODE' with element/range entries and the code at the right.
Row tables: 'DESCRIPTION | DETECTION RANGE | [FUSION SIZE] | CODE', one method per row.
"""
import re, pymupdf, common as C

PDF = r"D:\Documents\Laboratory Catalogues\MSALABS_CapabilitySchedule_MARCH-2025.pdf"
LAB = "MSALABS"
NUM = r"\d[\d,]*\.?\d*|\.\d+"
UNIT = r"(?:ppm|ppb|%|g/t|g/T)"
CODE_RE = re.compile(r"^[A-Z][A-Za-z]{1,3}-(?=[A-Za-z0-9]*\d)[A-Za-z0-9]{2,9}\*?$")
ENTRY_RE = re.compile(rf"(?<![A-Za-z0-9])(?P<el>(?:[A-Z][a-z]?\d{{0,2}}){{1,2}}O?\d{{0,2}}|LOI)\s+(?P<lo>{NUM})\s*(?P<lu>{UNIT})?\s*[-–—]\s*(?P<hi>{NUM})\s*(?P<hu>{UNIT})?")
NAMES = {"gold": "Au", "silver": "Ag", "platinum": "Pt", "palladium": "Pd", "copper": "Cu", "mercury": "Hg", "fluorine": "F",
         "lithium": "Li", "boron": "B", "uranium": "U", "tin": "Sn", "tungsten": "W", "sulphur": "S", "sulfur": "S", "carbon": "C",
         "ferrous iron": "FeO", "lead": "Pb", "zinc": "Zn", "iron": "Fe", "antimony": "Sb", "nickel": "Ni", "cobalt": "Co",
         "molybdenum": "Mo", "manganese": "Mn"}
# rows whose per-element ranges sit on a second line (page 22): transcribed from the page
MANUAL = {"AuAg-12": [("Au", 0.005, 10), ("Ag", 0.2, 100)], "AuAg-22": [("Au", 0.005, 10), ("Ag", 0.2, 100)],
          "FAS-413": [("Au", 0.9, 10000), ("Ag", 50, 10000)], "FAS-423": [("Au", 0.9, 10000), ("Ag", 50, 10000)],
          "FAS-113": [("Au", 0.002, 10), ("Pd", 0.002, 10), ("Pt", 0.005, 10)],
          "FAS-123": [("Au", 0.002, 10), ("Pd", 0.002, 10), ("Pt", 0.005, 10)],
          "FAS-213": [("Au", 0.01, 100), ("Pt", 0.01, 100), ("Pd", 0.01, 100)],
          "FAS-223": [("Au", 0.01, 100), ("Pt", 0.01, 100), ("Pd", 0.01, 100)]}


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


def unit_of(htxt):
    h = htxt.upper()
    if "(PPB" in h: return "ppb"
    if "(%" in h: return "%"
    return "ppm"


def norm_u(u):
    return "g/t" if u and u.lower() == "g/t" else u


def element_from_code(code):
    m = re.search(r"-\d?([A-Z][a-z]?O?)\d?$", code)
    if m and C.is_analyte(m.group(1)):
        return m.group(1)
    m = re.match(r"^(AU|AG|PT|PD|CU)-", code)
    return m.group(1).capitalize() if m else None


def element_from(desc):
    m = re.match(r"^(?:Total\s+|Ore[- ]grade\s+)?([A-Z][a-z]?)\b", desc)
    if m and C.is_analyte(m.group(1)):
        return m.group(1)
    for k, v in NAMES.items():
        if re.search(rf"\b{k}\b", desc.lower()):
            return v
    return None


def parse_page(page, pno):
    lines = C.lines_of(C.tokens(page))
    M, A = [], []
    heads = []
    for i, l in enumerate(lines):
        ts = [w["t"] for w in l["w"]]
        if "CODE" in ts and any(t in ("DETECTION", "RANGE", "DESCRIPTION") for t in ts):
            prev = line_text(lines[i - 1]["w"]) if i else ""
            htxt = (prev if prev.strip() in ("DETECTION",) or prev.startswith("DETECTION") else "") + " " + line_text(l["w"])
            code_x = [w for w in l["w"] if w["t"] == "CODE"][-1]["x0"]
            near = l["w"] + (lines[i - 1]["w"] if i else []) + (lines[i - 2]["w"] if i > 1 else [])
            rng_x = next((w["x0"] for w in near if w["t"] in ("DETECTION", "RANGE")), None)
            fus_x = next((w["x0"] for w in l["w"] if w["t"] == "FUSION"), None)
            heads.append({"i": i, "y": l["yc"], "row": "DESCRIPTION" in ts, "unit": unit_of(htxt), "code_x": code_x,
                          "rng_x": rng_x, "fus_x": fus_x, "title": ""})
    for n, h in enumerate(heads):
        # title: nearest upper-case line(s) above the header
        for k in range(h["i"] - 1, max(h["i"] - 5, -1), -1):
            t = line_text(lines[k]["w"]).strip()
            if t.isupper() and len(t) > 3 and "DETECTION" not in t and "SCHEDULE" not in t:
                h["title"] = t; break
        end = heads[n + 1]["i"] - (1 if heads[n + 1]["i"] and line_text(lines[heads[n + 1]["i"] - 1]["w"]).startswith("DETECTION") else 0) if n + 1 < len(heads) else len(lines)
        table_code, last_y, sub, last_desc, last_rng = None, h["y"], "", None, ""
        for l in lines[h["i"] + 1:end]:
            ws = l["w"]
            t = line_text(ws)
            if l["yc"] - last_y > 60 or t.startswith("MSALABS"):
                break
            last_y = l["yc"]
            if t.startswith(("Note", "*")):
                continue
            if t.isupper() and not re.search(r"\d", t) and not re.search(r"[A-Z]{2,4}-\S*\d", t):
                sub = t.strip(); last_desc = None
                continue
            cws = [w for w in ws if w["x0"] >= h["code_x"] - 20]
            joined = []
            for w in cws:
                if joined and (joined[-1]["t"].endswith("-") or w["x0"] - joined[-1]["x1"] < 1.5):
                    joined[-1] = {**joined[-1], "t": joined[-1]["t"] + w["t"], "x1": w["x1"]}
                else:
                    joined.append(dict(w))
            codes = [w["t"].rstrip("*") for w in joined if CODE_RE.match(w["t"])]
            body = [w for w in ws if w["x0"] < h["code_x"] - 20]
            bt = line_text(body)
            if h["row"]:
                if not codes:
                    continue
                code = codes[0]
                desc = line_text([w for w in body if h["rng_x"] is None or w["x0"] < h["rng_x"] - 8])
                rt = line_text([w for w in body if h["rng_x"] is not None and h["rng_x"] - 8 <= w["x0"] < (h["fus_x"] or 1e9) - 5])
                if not desc.strip() and last_desc:      # continuation row (e.g. '50g  FAS-121')
                    desc, rt = last_desc, rt or last_rng
                last_desc, last_rng = desc, rt
                wt = line_text([w for w in body if h["fus_x"] and w["x0"] >= h["fus_x"] - 5])
                wm = re.search(r"(\d+(?:\.\d+)?)\s*g", wt + " " + desc)
                M.append({"lab": LAB, "code": code, "page": pno, "section": h["title"], "subsection": sub or None,
                          "description": desc, "context": h["title"] + " " + sub, "weight": float(wm.group(1)) if wm else None})
                rm = re.search(rf"({NUM})\s*({UNIT})?\s*[-–—]\s*({NUM})\s*({UNIT})?", rt)
                if code in MANUAL:
                    for el_, lo_, hi_ in MANUAL[code]:
                        A.append({"lab": LAB, "code": code, "analyte": el_, "lo": lo_, "lo_unit": "ppm", "hi": hi_, "hi_unit": "ppm",
                                  "page": pno, "note": "transcribed from page (ranges on a second line)"})
                    continue
                el = element_from_code(code) or element_from(desc) or element_from(sub) or element_from(h["title"])
                if rm and el:
                    hu = norm_u(rm.group(4)) or h["unit"]
                    A.append({"lab": LAB, "code": code, "analyte": el, "lo": num(rm.group(1)), "lo_unit": norm_u(rm.group(2)) or hu,
                              "hi": num(rm.group(3)), "hi_unit": hu, "page": pno, "note": None})
                continue
            # grid mode
            words = re.findall(r"[A-Za-z]{4,}", bt)
            if codes and len(words) >= 3:          # add-on / variant row with its own description
                code = codes[0]
                if "xx" in code.lower():
                    continue
                M.append({"lab": LAB, "code": code, "page": pno, "section": h["title"], "subsection": None,
                          "description": bt, "context": h["title"], "weight": None})
                plus = re.search(r"\+\s*([A-Z][a-z]?)\b", bt)
                rm = re.search(rf"({NUM})\s*({UNIT})?\s*[-–]\s*({NUM})\s*({UNIT})?", bt)
                if plus and rm and C.is_analyte(plus.group(1)):
                    A.append({"lab": LAB, "code": code, "analyte": plus.group(1), "lo": num(rm.group(1)),
                              "lo_unit": norm_u(rm.group(2) or rm.group(4)) or h["unit"], "hi": num(rm.group(3)),
                              "hi_unit": norm_u(rm.group(4)) or h["unit"], "page": pno, "note": f"add-on to {table_code}"})
                continue
            if codes and table_code is None:
                table_code = codes[0]
                M.append({"lab": LAB, "code": table_code, "page": pno, "section": h["title"], "subsection": None,
                          "description": h["title"], "context": h["title"], "weight": None})
            for m in ENTRY_RE.finditer(bt.replace("−", "-")):
                el = m.group("el")
                if not (C.is_analyte(el) or el == "LOI"):
                    continue
                hu = norm_u(m.group("hu")) or h["unit"]
                lu = norm_u(m.group("lu")) or hu
                A.append({"lab": LAB, "code": table_code or "?", "analyte": el, "lo": num(m.group("lo")), "lo_unit": lu,
                          "hi": num(m.group("hi")), "hi_unit": hu, "page": pno, "note": None})
        # entries read before the code appeared on a later line
        for a in A:
            if a["code"] == "?" and a["page"] == pno and table_code:
                a["code"] = table_code
    return M, [a for a in A if a["code"] != "?"]


def run():
    d = pymupdf.open(PDF)
    M, A = [], []
    for i, p in enumerate(d):
        if 20 <= i + 1 <= 43:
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
