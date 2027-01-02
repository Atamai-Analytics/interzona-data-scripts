"""Checks the facts pulled from the trial reports: every printed figure must be on the page it cites, and the accounts must add up."""
import json, os, re, sys, glob
H = "data/company_reports_trial"; os.chdir(os.path.dirname(os.path.abspath(__file__)))
ROOT = r"D:\CriticalMineralsDB\Documents\Company_Reports_Trial_20270102"; PG = {}
def pages(c, f):
    k = os.path.join(ROOT, c, f[:-4] + ".txt")
    if k not in PG: PG[k] = open(k, encoding="utf8").read().split("\f") if os.path.exists(k) else None
    return PG[k]
sq = lambda s: re.sub(r"[\s\u00a0\u2009\u202f]", "", s).replace("\u2212", "-").replace("\u2013", "-")
def num(s, dots=False):
    """dots=True: Indonesian style, 90.075 = ninety thousand and 1,5 = one and a half."""
    s = sq(str(s)); neg = s.startswith("(") or s.startswith("-"); s = re.sub(r"[^\d.,]", "", s)
    if (dots and re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?|\d+,\d{1,2}", s)) or re.fullmatch(r"\d{1,3}(\.\d{3}){2,}(,\d+)?|\d{1,3}(\.\d{3})+,\d+", s): s = s.replace(".", "").replace(",", ".")
    s = s.replace(",", ""); return (-1 if neg else 1) * float(s) if s else None
DOTS = {"Harita"}
def check(c):
    n_ = lambda v: num(v, c in DOTS)
    J = json.load(open(f"{H}/{c}.json", encoding="utf8")); E, W = [], []
    def on(f, p, v, w):
        P = pages(c, f)
        if P is None: E.append(f"{w}: no such file {f}"); return
        if not (isinstance(p, int) and 1 <= p <= len(P)): E.append(f"{w}: bad page {p}"); return
        if not re.search(r"(?<![\d.,])" + re.escape(re.sub(r"[^\d.,]", "", sq(str(v))).strip(".,")) + r"(?!\d|[.,]\d)", re.sub(r"(?<=\d)[ \u00a0](?=\d{3}\b)", "", P[p-1])) and re.sub(r"[^\d.,]", "", sq(str(v))) not in sq(P[p-1]): E.append(f"{w}: {v} is not on page {p} of {f}")
    S = {}
    for s in J["statements"]:
        y = s["period_end"]; I = {k: n_(v["printed"]) for k, v in s["items"].items()}
        if y in S: E.append(f"{y} twice")
        S[y] = I
        for k, v in s["items"].items(): on(s["file"], v["page"], v["printed"], f"{y} {k}")
        def add(a, t, n):
            if a is not None and t is not None and abs(a - t) > max(abs(t) * .006, 1.5): W.append(f"{y} {n}: {a:g} against {t:g}")
        g = I.get
        if None not in (g("total_liabilities"), g("total_equity")): add(g("total_liabilities") + g("total_equity"), g("total_assets"), "liabilities + equity = assets")
        if None not in (g("revenue"), g("cost_of_revenue")): add(g("revenue") - abs(g("cost_of_revenue")), g("gross_profit"), "revenue - cost = gross profit")
        if g("net_income") and g("eps_basic") and g("net_income") * g("eps_basic") < 0: W.append(f"{y} profit and earnings per share have opposite signs")
        miss = [k for k in ("revenue", "net_income", "total_assets", "cash_and_equivalents", "operating_cash_flow") if k not in I]
        if miss: W.append(f"{y} missing {miss}")
    Y = {}
    for m in J["metrics"]:
        on(m["file"], m["page"], m["printed"], f"{m['period_end']} {m['asset']} {m['metric']}")
        k = (m["asset"], m["commodity"], m["metric"], m["unit"], m.get("basis")); Y.setdefault(k, {}).setdefault(m["period_end"], set()).add(n_(m["printed"]))
    for k, v in Y.items():
        if any(len(x) > 1 for x in v.values()): W.append(f"two values for one year: {k}")
        q = [next(iter(x)) for _, x in sorted(v.items())]
        for a, b in zip(q, q[1:]):
            if a and b and not .25 < b / a < 4: W.append(f"big jump {a:g} -> {b:g}: {k}")
    for n in J["notes"]:
        P = pages(c, n["file"])
        if P is None or not 1 <= n["page"] <= len(P): E.append(f"note page {n}")
    print(f"{c}: {len(J['statements'])} years, {sum(len(s['items']) for s in J['statements'])} account figures, {len(J['metrics'])} output figures, {len(J['notes'])} notes | ERRORS {len(E)} | to look at {len(W)}")
    for e in E: print("  ERROR", e)
    for w in W: print("  look", w)
    return len(E)
if __name__ == "__main__":
    sys.exit(1 if sum(check(c) for c in (sys.argv[1:] or [os.path.basename(f)[:-5] for f in sorted(glob.glob(H + "/*.json"))])) else 0)
