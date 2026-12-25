"""Share of announced studies whose project reached production. Reads the two CSVs only; no database, no web.  python study_track_record_odds.py"""
import csv, os, sys
from math import sqrt
sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__)); MIN_N = 15

def wilson(k, n, z=1.96):
    if not n: return (None, None)
    p = k / n; d = 1 + z * z / n; m = (p + z * z / (2 * n)) / d; h = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0, m - h), min(1, m + h))

def ym(s, end=False):
    """'2008-03' -> months; a bare year is read as December (production) or January (study), the cautious way round."""
    y, _, m = str(s).partition("-"); return int(y) * 12 + (int(m[:2]) if m else (12 if end else 1))

def load():
    read = lambda f: list(csv.DictReader(open(os.path.join(HERE, f), encoding="utf-8")))
    out = {r["project_id"]: r for r in read("study_track_record_outcomes.csv")}
    return [{**r, **{k: out[r["project_id"]][k] for k in ("outcome", "production_date")}} for r in read("study_track_record_sample.csv")]

def show(rows, label):
    n = len(rows); known = [r for r in rows if r["outcome"] != "UNKNOWN"]
    done = [r for r in rows if r["outcome"] == "PRODUCED"]
    ten = [r for r in done if ym(r["production_date"], True) - ym(r["study_date"]) <= 120]
    line = f"{label:34} n={n:2}  produced={len(done):2}  within 10y={len(ten):2}  building={sum(r['outcome'] == 'BUILDING' for r in rows)}  not built={sum(r['outcome'] == 'NOT_BUILT' for r in rows):2}  unknown={n - len(known)}"
    if n >= MIN_N:
        for t, k in (("to date", len(done)), ("10y", len(ten))):
            a, b = wilson(k, n); line += f"  | {t} {k / n:.0%} ({a:.0%}-{b:.0%})"
    else: line += f"  | no odds: fewer than {MIN_N}"
    print(line)

if __name__ == "__main__":
    R = load(); st = lambda s: [r for r in R if r["stage"] == s]
    for s in ("SCOPING", "PFS", "FS"): show(st(s), s)
    print("\nChecks"); show([r for r in st("FS") if r["project"] != "Oyu Tolgoi"], "FS without Oyu Tolgoi")
    show([r for r in st("FS") if r["project"] not in ("Oyu Tolgoi", "Johnson Camp")], "FS also without the restart")
    show([r for r in st("SCOPING") if r["project"] != "Carmacks"], "SCOPING without Carmacks (after FS)")
    copper = lambda r: r["metals"].startswith("Cu")
    for s in ("SCOPING", "FS"): show([r for r in st(s) if copper(r)], s + ", copper the main metal")
    for s in ("SCOPING", "FS"):
        for a, b in ((2005, 2008), (2009, 2015)): show([r for r in st(s) if a <= int(r["study_date"][:4]) <= b], f"{s} {a}-{b}")
    yrs = sorted((ym(r["production_date"], True) - ym(r["study_date"])) / 12 for r in st("FS") if r["outcome"] == "PRODUCED")
    print("\nYears, FS to production:", [round(y, 1) for y in yrs])
