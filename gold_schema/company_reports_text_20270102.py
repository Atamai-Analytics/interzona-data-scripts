"""Checks each downloaded report opens, then writes its text page by page and an index of the pages that hold the accounts, output and reserves."""
import fitz, glob, json, os, re, sys
from concurrent.futures import ProcessPoolExecutor
ROOT = r"D:\CriticalMineralsDB\Documents\Company_Reports_Trial_20270102"
K = {"income": r"(income statement|statements? of (profit|comprehensive income|income|earnings|loss|operations)|profit or loss).{0,1500}(revenue|sales).{0,2500}(tax)", "balance": r"(balance sheets?|statements? of financial position).{0,2500}total assets", "cash": r"(statements? of cash ?flows?|cash flow statements?).{0,3000}(investing activities)",
 "production": r"(production|produced|output).{0,600}(tonnes|kt|koz|oz|dmt|wmt)", "cost": r"(C1|AISC|all-in sustaining|cash cost|unit cost|FOB)", "reserves": r"(proved|proven).{0,300}probable"}
def one(f):
    t = f[:-4] + ".txt"
    try: d = fitz.open(f)
    except Exception as e: return f, "CANNOT OPEN " + str(e)[:60], {}
    P = [p.get_text("text", sort=True) for p in d] if not os.path.exists(t) else open(t, encoding="utf8").read().split("\f")
    if not os.path.exists(t): open(t, "w", encoding="utf8").write("\f".join(P))
    idx = {k: [i + 1 for i, p in enumerate(P) if re.search(v, p, re.I | re.S) and len(re.findall(r"\d[\d,.]{2,}", p)) > (15 if k in ("income", "balance", "cash", "reserves") else 10)][:40] for k, v in K.items()}
    return f, f"{len(P)} pages, {sum(map(len, P))//1000}k chars, title: {re.sub(r'\s+', ' ', ' '.join(P[:3]))[:110]}", idx
if __name__ == "__main__":
    F = [f for n in (sys.argv[1:] or ["*"]) for f in sorted(glob.glob(os.path.join(ROOT, n, "*.pdf")))]
    out = {}
    with ProcessPoolExecutor(4) as ex:
        for f, s, i in ex.map(one, F): out[os.path.relpath(f, ROOT)] = i; print(os.path.relpath(f, ROOT), "|", s, "|", {k: len(v) for k, v in i.items()}, flush=True)
    p = os.path.join(ROOT, "page_index.json"); old = json.load(open(p)) if os.path.exists(p) else {}; old.update(out); json.dump(old, open(p, "w"), indent=1)
