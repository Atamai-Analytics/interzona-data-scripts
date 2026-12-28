"""USGS Mineral Commodity Summaries 2015-2021 (PDF only): world production tables -> gold_schema/mcs_pdf_production_20261228.json.  Run with python -I -X utf8.
 Superscript footnote marks are told apart from digits by font size, so '7105,000' in the text layer becomes 105,000 with footnote 7. Capacity and reserves columns are left out."""
import sys, re, json, collections, os
sys.path.append("C:/Users/dean/AppData/Roaming/Python/Python314/site-packages")
import pymupdf
from concurrent.futures import ProcessPoolExecutor
SRC = "D:/CriticalMineralsDB/USA/MCS_2015_2021/mcs%d.pdf"
VAL = re.compile(r"^\*?(?:[<>]?\d[\d,]*\.?\d*|\.\d+|—|–|-|W|NA|Less than.*|\(\s*\))$", re.I)


def lines(p):
    ch = [(c["bbox"][0], c["origin"][1], c["bbox"][2], c["c"], s["size"], bool(s["flags"] & 1)) for b in p.get_text("rawdict")["blocks"] for l in b.get("lines", []) for s in l["spans"] for c in s["chars"]]
    if not any(c[3].strip() for c in ch): return []
    main = collections.Counter(round(c[4], 1) for c in ch if c[3].strip()).most_common(1)[0][0]
    L = []
    for c in sorted((c for c in ch if c[4] > main * .72 and not c[5]), key=lambda c: (c[1], c[0])):
        if L and abs(c[1] - L[-1][0]) < 3: L[-1][1].append(c)
        else: L.append([c[1], [c], []])
    for c in ch:
        if (c[4] > main * .72 and not c[5]) or not c[3].strip(): continue
        q = [l for l in L if -2 < l[0] - c[1] < 8]
        if q: min(q, key=lambda l: abs(l[0] - c[1] - 3))[2].append(c)
        else: L.append([c[1] + 3, [], [c]])
    R = []
    for y, cs, ss in sorted(L, key=lambda l: l[0]):
        P, X = [], []
        for c in sorted(cs, key=lambda c: c[0]):
            if c[3].isspace(): continue
            gap = c[0] - P[-1][2] if P else 99
            if gap < 1.2: P[-1][0] += c[3]; P[-1][2] = c[2]
            elif gap < 7.5 and not (re.search(r"[\d—]$", P[-1][0]) and re.match(r"[\d—]", c[3])): P[-1][0] += " " + c[3]; P[-1][2] = c[2]
            else: P.append([c[3], c[0], c[2]])
        for c in sorted(ss, key=lambda c: c[0]):
            if X and c[0] - X[-1][2] < 4: X[-1][0] += c[3]; X[-1][2] = c[2]
            else: X.append([c[3], c[0], c[2]])
        R.append((y, P, X))
    return R


def notes(R):
    out, cur = {}, None
    for y, P, X in R:
        t = " ".join(p[0] for p in P)
        if X and (not P or X[0][1] <= P[0][1]) and re.fullmatch(r"\d{1,2}|e", X[0][0]): cur = X[0][0]; out[cur] = t
        elif re.match(r"(U\.S\. Geological Survey|Prepared by)", t): cur = None
        elif cur: out[cur] += " " + t
    return out


def edition(y):
    d = pymupdf.open(SRC % y); out, log = [], []; title = unit = None
    for i, p in enumerate(d):
        R = lines(p); T = [" ".join(t[0] for t in r[1]) for r in R]
        for k, t in enumerate(T[:14]):
            if re.match(r"\[?\(?Data in ", t):
                u = " ".join(T[k:k + 3]); unit = u[:200]; title = next((x for x in T[:k][::-1] if re.search("[A-Z]{3}", x) and x == x.upper()), None); break
        s = next((k for k, t in enumerate(T) if re.match(r"World\b.*(Production|Capacity|Reserves|Resources)", t) and not re.match("World Resources", t)), None)
        if s is None: continue
        title = title or next((x for x in T if re.search("[A-Z]{3}", re.sub(r"\W", "", x)) and x == x.upper()), "?")
        e = next((k for k in range(s + 1, len(T)) if re.match("World Resources", T[k])), len(T))
        yk = next((k for k in range(s, e) if sum(bool(re.fullmatch(r"20[12]\d", t[0])) for t in R[k][1]) >= 2), None)
        if yk is None: title_, title, unit = title, None, None; log.append(("no years", title_)); continue
        ya = [t for t in R[yk][1] if re.fullmatch(r"20[12]\d", t[0])]; pa = [j for j in range(len(ya) - 1) if (ya[j][0], ya[j + 1][0]) == (str(y - 2), str(y - 1))]
        cols = [ya[j + n] for j in pa for n in (0, 1)]; other = [t[2] for t in ya if t not in cols]   # a lone year heads a reserves column
        fn = notes(R[e:])
        fnp = notes(R[s:]) ; fn = {**fnp, **fn}
        H = [t for k in range(s + 1, yk) for t in R[k][1]]; C = []
        for j, c in enumerate(cols):
            pr = cols[j - j % 2:j - j % 2 + 2]; a, b = pr[0][1], pr[-1][2]; mid = (a + b) / 2
            h = " / ".join(t[0] for t in H if t[1] < b + 6 and t[2] > a - 6)
            est = any(x[0] == "e" and -2 < x[1] - c[2] < 6 for x in R[yk][2]) or any("e" in x[0] and any(x[1] - t[2] < 6 and x[1] >= t[2] - 2 and t[1] < b + 6 and t[2] > a - 6 for t in H) for k in range(s + 1, yk) for x in R[k][2])
            C.append(dict(year=int(c[0]), x1=c[2], head=h, est=est))
        sec = None; pend = None
        for k in range(yk + 1, e):
            P, X = R[k][1], R[k][2]
            if not P: continue
            lab = [t for t in P if t[1] < cols[0][1] - 8 and not VAL.match(t[0])]; name = re.sub(r"[\s,]+$", "", " ".join(t[0] for t in lab)).strip()
            if name.endswith(":") and len(P) == len(lab): sec = name[:-1]; continue
            if pend: name = pend + " " + name; pend = None
            V = {}
            for t in P:
                if t in lab or not VAL.match(t[0]): continue
                j = min(range(len(C)), key=lambda j: abs(t[2] - C[j]["x1"]))
                if any(abs(t[2] - o) < abs(t[2] - C[j]["x1"]) for o in other): continue
                if abs(t[2] - C[j]["x1"]) < 21 and j not in V: V[j] = t
            for x in X:    # a cell that is only a footnote mark, such as (9)
                if re.fullmatch(r"\(\d+\)", x[0]) and x[1] > cols[0][1] - 25:
                    j = min(range(len(C)), key=lambda j: abs(x[2] - C[j]["x1"]))
                    if j not in V and abs(x[2] - C[j]["x1"]) < 21: V[j] = [x[0], x[1], x[2]]
            if not V:
                if name and re.match("[A-Z]", name) and len(name) < 60 and len(P) == len(lab): log.append(("no values", title, name))
                continue
            if not name: log.append(("no name", title, T[k])); continue
            mk = lambda x: re.findall(r"\d+|e", x)
            lm = [m for x in X if x[2] < min(v[1] for v in V.values()) - 9 for m in mk(x[0])]
            for j, v in V.items():
                vm = [m for x in X if -9 < v[1] - x[2] < 6 and x[0] != v[0] for m in mk(x[0])]; fm = list(dict.fromkeys(lm + vm + (mk(v[0]) if v[0].startswith("(") else [])))
                out.append(dict(edition=y, page=i + 1, title=title, unit=unit, section=sec, head=C[j]["head"], col=j, name=name, year=C[j]["year"], raw=v[0], est=C[j]["est"] or "e" in fm, notes=[fn[m] for m in fm if m != "e" and m in fn], marks=fm, body=" ".join(T[s:yk])[:400]))
        title = unit = None
    return out, log


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as ex: Z = list(ex.map(edition, range(2015, 2022)))
    R = [r for z in Z for r in z[0]]; json.dump(R, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "mcs_pdf_production_20261228.json"), "w", encoding="utf-8"), ensure_ascii=False)
    for y, z in zip(range(2015, 2022), Z): print(y, len(z[0]), [l for l in z[1] if l[0] != "no years"][:12])
