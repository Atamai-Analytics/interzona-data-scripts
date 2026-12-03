"""ALS 2025 Geochemistry Fee Schedule (CAD) -> method + analyte rows."""
import re, pymupdf, common as C

PDF = r"D:\Documents\Laboratory Catalogues\ALS Geochemistry Fee Schedule CAD 2025.pdf"
LAB = "ALS"
CODE_RE = re.compile(r"^\*?(?:\(\+\)-)?[A-Z][A-Za-z0-9]{0,4}[-_][A-Za-z0-9]+(?:-[A-Za-z0-9]+)?[a-z]?\*?™?\*?$")
RANGE_RE = re.compile(r"^[<>]?\d*\.?\d+(?:%|ppb|ppm|g/t)?(?:-\d*\.?\d+)?(?:%|ppb|ppm|g/t)?$")
NOT_CODES = {"ICP-AES", "ICP-MS", "AR-AA", "FA-AA", "ICP-OES"}


def headers(lines):
    out = []
    for i, l in enumerate(lines):
        ts = [w["t"] for w in l["w"]]
        if "CODE" not in ts or "PRICE" not in ts:
            continue
        near = [w for m in lines if abs(m["yc"] - l["yc"]) < 14 for w in m["w"]]
        an = [w for w in near if w["t"].startswith("ANALYTE")]
        if not an:
            continue
        h = {"y": l["yc"]}
        for w in near:
            t = w["t"]
            if t == "CODE" and abs(w["y0"] - l["w"][0]["y0"]) < 14: h.setdefault("code", w["x0"])
            elif t.startswith("ANALYTE"): h.setdefault("an", w["x0"])
            elif t == "DESCRIPTION": h.setdefault("desc", w["x0"])
            elif t == "PRICE": h.setdefault("price", w["x0"])
        txt = " ".join(w["t"] for w in near)
        m = re.search(r"\((ppm|ppb|%|mg/L|µg/L|\S*g/L)\)", txt)
        h["unit"] = m.group(1) if m else "ppm"
        h["dl_only"] = "LIMIT" in txt
        h["x0"], h["x1"] = h["code"] - 16, h.get("price", 560) - 4
        if not any(abs(o["y"] - h["y"]) < 14 and abs(o["code"] - h["code"]) < 20 for o in out):
            out.append(h)
    return out


def rules(page):
    """y positions of horizontal rules (cell boundaries)."""
    segs = []
    for dr in page.get_drawings():
        for it in dr["items"]:
            if it[0] == "l" and abs(it[1].y - it[2].y) < 0.6 and abs(it[2].x - it[1].x) > 20:
                segs.append((it[1].y, min(it[1].x, it[2].x), max(it[1].x, it[2].x)))
            elif it[0] == "re" and it[1].height < 1.2 and it[1].width > 20:
                segs.append((it[1].y0, it[1].x0, it[1].x1))
            elif it[0] == "re" and it[1].width > 20:  # filled header/body boxes: use their edges
                segs.append((it[1].y0, it[1].x0, it[1].x1)); segs.append((it[1].y1, it[1].x0, it[1].x1))
    return segs


def norm_code(t):
    """Catalogue prints some codes with '_' (ME_XRF26, Au_SCR21); ALS codes use '-'."""
    return t.replace("*", "").replace("™", "").replace("†", "").replace("_", "-")


def attach_subscripts(ws):
    """Glue small subscript digits onto the token they follow (Cr + 2 -> Cr2, O + 3 -> O3)."""
    if not ws:
        return ws
    big = max(w["size"] for w in ws)
    subs = [w for w in ws if re.fullmatch(r"\d", w["t"]) and w["size"] < big * 0.75]
    rest = [dict(w) for w in ws if not any(w is s_ for s_ in subs)]
    for s_ in sorted(subs, key=lambda w: w["x0"]):
        host = [w for w in rest if w["x1"] <= s_["x0"] + 2.5 and s_["x0"] - w["x1"] < 4]
        if host:
            h_ = max(host, key=lambda w: w["x1"])
            h_["t"] += s_["t"]; h_["x1"] = max(h_["x1"], s_["x1"])
    return sorted(rest, key=lambda w: w["x0"])


def pairs_in(ws, h, area_x0, area_x1):
    """Element/range pairs from one line's tokens in the analyte area."""
    toks = attach_subscripts([w for w in ws if area_x0 - 3 <= w["x0"] < area_x1 - 3])
    words = [w for w in toks if re.fullmatch(r"[A-Za-z/()-]{3,}[.,]?", w["t"]) and not C.is_analyte(w["t"])
             and w["t"] not in ("Total", "Various")]
    if len(words) >= 3:  # descriptive text in the cell: only keep pairs left of the text
        toks = [w for w in toks if w["x0"] < words[0]["x0"] - 1]
    out, i = [], 0
    while i < len(toks):
        el, used = None, 0
        for k in (3, 2, 1):
            if i + k <= len(toks):
                cand = C.join_analyte(toks[i:i + k])
                if cand and (k == 1 or all(toks[i + j + 1]["x0"] - toks[i + j]["x1"] < 4 for j in range(k - 1))):
                    el, used = cand, k
                    break
        if not el:
            i += 1
            continue
        j = i + used
        acc, best, best_j, prev = "", "", j, toks[j - 1]
        while j < len(toks) and not toks[j]["t"][:1].isupper() and not toks[j]["t"].startswith("$") and len(acc) < 25:
            if acc and toks[j]["x0"] - prev["x1"] > 6:
                break
            acc += toks[j]["t"]
            prev = toks[j]
            j += 1
            cand = acc.replace("–", "-").replace(",", "")
            if RANGE_RE.match(cand):
                best, best_j = cand, j
        rng = best if best else acc.replace("–", "-").replace(",", "")
        if best:
            j = best_j
        if RANGE_RE.match(rng):
            out.append({"el": el, "rng": rng, "y": toks[i]["y0"]})
        else:
            out.append({"el": el, "rng": None, "y": toks[i]["y0"], "x": toks[i]["x0"]})
        i = j
    return out


def row_mode_desc(t):
    """True when a description holds only sample-size text (part of a merged description cell)."""
    return not re.sub(r"\d+(?:\.\d+)?\s?k?g\s*(?:sample)?|\s|[.,]", "", t or "")


def context_left(lines, h, ytop=None):
    """Section heading (large font, left column) nearest above the table, plus its paragraph."""
    left = [(l["yc"], [w for w in l["w"] if w["x1"] < h["code"] - 8]) for l in lines]
    left = [(y, ws) for y, ws in left if ws]
    heads = [(y, ws) for y, ws in left if max(w["size"] for w in ws) >= 11 and y <= h["y"] + 60]
    if not heads:
        return ""
    y0 = heads[-1][0]
    # heading may wrap over several lines: walk back while lines are large and close
    k = [y for y, _ in heads]
    idx = len(k) - 1
    while idx > 0 and k[idx] - k[idx - 1] < 30:
        idx -= 1
    ystart = k[idx]
    title, para, last_big = [], [], None
    for y, ws in left:
        if y < ystart - 1:
            continue
        big = max(w["size"] for w in ws) >= 11
        if big and last_big is not None and y - last_big > 30:
            break  # next section heading
        if big:
            last_big = y
        if y > h["y"] + 150:
            break
        (title if big else para).append(" ".join(w["t"] for w in ws))
    return " ".join(title) + " | " + " ".join(para)


def parse_page(page, pno, debug=False):
    lines = C.lines_of(C.tokens(page))
    hs = headers(lines)
    segs = rules(page)
    methods, analytes = [], []
    for n, h in enumerate(hs):
        below = [g["y"] for g in hs if g["y"] > h["y"] + 1 and g["x0"] < h["x1"] and g["x1"] > h["x0"]]
        ybot = min(below) - 14 if below else 10_000
        body = []
        for l in lines:
            if h["y"] + 2 < l["yc"] < ybot:
                ws = [w for w in l["w"] if h["x0"] <= w["x0"] < h["x1"] + 4]
                if ws:
                    body.append({"yc": l["yc"], "w": ws})
        # stop the table at the first big vertical gap (end of table / footnote)
        trimmed, last = [], h["y"]
        for b in body:
            if b["yc"] - last > 40:
                break
            if b["w"][0]["t"].startswith("*") and not CODE_RE.match(b["w"][0]["t"]) and b["w"][0]["x0"] < h["code"] - 2 and len(b["w"]) > 3:
                break  # footnote line
            trimmed.append(b); last = b["yc"]
        area_x1 = h.get("desc", h["x1"])
        if trimmed:
            ybot = min(ybot, trimmed[-1]["yc"] + 12)
        codes, pairs, cell_text = [], [], []
        for b in trimmed:
            for w in b["w"]:
                if w["x0"] < h["an"] - 4:
                    if CODE_RE.match(w["t"]) and norm_code(w["t"]) not in NOT_CODES:
                        codes.append({"code": norm_code(w["t"]), "y": b["yc"], "variant": w["t"].startswith("*")})
                    else:
                        cell_text.append((b["yc"], w["t"]))
            pairs += pairs_in(b["w"], h, h["an"] - 8, area_x1)
        # orphan elements (merged cells): pair each with the nearest orphan range token
        orphan_rng = []
        for b in trimmed:
            run, runs = [], []
            for w in sorted(b["w"], key=lambda w: w["x0"]):
                if h["an"] - 3 <= w["x0"] < area_x1 - 3 and not w["t"][:1].isupper() and not w["t"].startswith("$"):
                    if run and w["x0"] - run[-1]["x1"] > 6:
                        runs.append(run); run = []
                    run.append(w)
                else:
                    if run: runs.append(run); run = []
            if run: runs.append(run)
            for r in runs:
                t = "".join(w["t"] for w in r).replace("–", "-").replace(",", "")
                if RANGE_RE.match(t) and not any(p_["rng"] == t and abs(p_["y"] - r[0]["y0"]) < 2 for p_ in pairs):
                    orphan_rng.append({"rng": t, "y": r[0]["y0"]})
        descs = {}
        if "desc" in h:
            for b in trimmed:
                d = " ".join(w["t"] for w in b["w"] if h["desc"] - 3 <= w["x0"] < h["x1"] and not w["t"].startswith("$"))
                if d: descs[b["yc"]] = d
        title = context_left(lines, h)
        weight_txt = " ".join(t for _, t in cell_text)
        bys = sorted({round(y, 1) for y, x0, x1 in segs if x0 <= h["code"] + 2 and x1 >= h["code"] + 25
                      and h["y"] + 4 < y < ybot + 2})
        cells = list(zip([h["y"] + 6] + bys, bys + [ybot + 2]))
        cell_of = lambda y: next((k for k, (a, b) in enumerate(cells) if a - 1 <= y < b), len(cells) - 1)
        by_cell = {}
        for p_ in pairs:
            by_cell.setdefault(cell_of(p_["y"] + 4), []).append(p_)
        if debug:
            print(pno, "codes", [(c["code"], cell_of(c["y"])) for c in codes], "cells", len(cells),
                  {k: len(v) for k, v in by_cell.items()})
        cell_codes = {}
        for c in codes:
            cell_codes.setdefault(cell_of(c["y"]), []).append(c)
        for c in codes:
            k = cell_of(c["y"])
            mine = by_cell.get(k, [])
            cc = cell_codes[k]
            if len(cc) > 1 and len(mine) == len(cc) and all(
                    any(abs(p_["y"] + 4 - x["y"]) < 4 for p_ in mine) for x in cc):
                mine = [min(mine, key=lambda p_: abs(p_["y"] + 4 - c["y"]))]
            if not mine and pairs:  # merged analyte cell spanning several code rows
                mine = [min(pairs, key=lambda p_: abs(p_["y"] + 4 - c["y"]))]
            out = []
            for p_ in mine:
                rng = p_["rng"]
                if rng is None and orphan_rng:
                    rng = min(orphan_rng, key=lambda r: abs(r["y"] + 4 - c["y"]))["rng"]
                out.append({"el": p_["el"], "rng": rng})
            if len(out) > 1:
                out = [o for o in out if o["rng"]] or out
            a_, b_ = cells[k]
            desc = " ".join(v for y, v in descs.items() if a_ - 1 <= y < b_)
            if row_mode_desc(desc) and descs:
                # merged description cell: use the nearest description line with real text above/at this code
                cand = [(y, v) for y, v in descs.items() if not row_mode_desc(v) and y <= c["y"] + 6]
                if cand:
                    desc = max(cand)[1] + " " + desc
            wts = [(abs(b["yc"] - c["y"]), t) for b in trimmed for t in [" ".join(w["t"] for w in b["w"])]
                   for _ in [0] if re.search(r"\b\d+(?:\.\d+)?\s?(?:k?g)\b", t)]
            ctext = " ".join(t for y, t in cell_text if a_ - 1 <= y < b_)
            wline = min(wts)[1] if wts else ""
            wm = re.findall(r"(\d+(?:\.\d+)?)\s?(kg|g)\b", wline)
            if len(wm) > 1:  # several weights on one line: take the one nearest the code row horizontally? use order of codes
                same = [x for x in cell_codes[k]]
                idx = same.index(c) if c in same else 0
                wm = [wm[min(idx, len(wm) - 1)]]
            weight = (float(wm[0][0]) * (1000 if wm[0][1] == "kg" else 1)) if wm else None
            methods.append({"lab": LAB, "code": c["code"], "page": pno, "section": title.split(" | ")[0][:80], "subsection": None,
                            "description": desc, "context": title, "cell": ctext, "variant": c["variant"], "weight": weight,
                            "unit_hint": h["unit"], "dl_only": h["dl_only"]})
            for p_ in out:
                analytes.append({"lab": LAB, "code": c["code"], "analyte": p_["el"], "range_raw": p_["rng"],
                                 "unit_hint": h["unit"], "dl_only": h["dl_only"], "page": pno})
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
    print(len(M), "method rows", len(set(m["code"] for m in M)), "codes;", len(A), "analyte rows;",
          sum(1 for a in A if not a["range_raw"]), "without range")
    for pg in sorted(set(m["page"] for m in M)):
        cs = collections.OrderedDict((m["code"], 0) for m in M if m["page"] == pg)
        for a in A:
            if a["page"] == pg: cs[a["code"]] += 1
        print(pg, dict(cs))
