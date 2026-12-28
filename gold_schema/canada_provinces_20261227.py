"""Fill the missing province of Canadian sites filed only under 'Canada'.   --dry | --apply | --undo
Evidence 1: the province named in the record's own text (MRDS 'Location: X, Canada'). Evidence 2: the province of the 15 nearest GeoNames places within 40 km.
Set when the text province is among them; on position alone when all of them agree. Everything else is listed, not changed."""
import collections, csv, os, sys
GEO = "D:/CriticalMineralsDB/World/geonames_20261113"   # GeoNames, CC BY 4.0
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from load_gbase_grids_20261222 import connect
from psycopg2.extras import execute_values
TAG, BK = "canada_provinces_20261227", os.path.join(HERE, "canada_provinces_backup_20261227.csv")
MODE = [a for a in ("--dry", "--apply", "--undo") if a in sys.argv]; assert len(MODE) == 1, __doc__
MODE = MODE[0]; con, c = connect(); con.rollback(); con.autocommit = False
if MODE == "--dry": con.set_session(readonly=True)
if MODE == "--undo":
    ids = [int(r["occurrence_id"]) for r in csv.DictReader(open(BK, encoding="utf-8")) if r["result"] == "set"]
    c.execute("UPDATE core.occurrences SET jurisdiction_id=796 WHERE occurrence_id = ANY(%s)", (ids,)); print("restored", c.rowcount); con.commit(); sys.exit()
c.execute("SELECT jurisdiction_id, name FROM core.jurisdictions WHERE parent_jurisdiction_id = 796"); J = {n: i for i, n in c.fetchall()}; N = {i: n for n, i in J.items()}
FIX = {"Newfoundland": "Newfoundland and Labrador", "Labrador": "Newfoundland and Labrador", "Yukon Territory*": "Yukon", "Yukon Territory": "Yukon", "Québec": "Quebec"}
import math, numpy as np
from scipy.spatial import cKDTree
AD = {l.split("\t")[0][3:]: l.split("\t")[1] for l in open(GEO + "/admin1CodesASCII.txt", encoding="utf-8") if l.startswith("CA.")}
def xyz(la, lo):
    la, lo = np.radians(la), np.radians(lo); return np.c_[np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)] * 6371.0
G = [l.split("\t") for l in open(GEO + "/derived/CA_places.tsv", encoding="utf-8")]; P = np.array([AD[g[2]] for g in G], dtype=object); assert set(P) == set(J), set(P) ^ set(J)
T = cKDTree(xyz(np.array([float(g[0]) for g in G]), np.array([float(g[1]) for g in G])))
c.execute("""SELECT occurrence_id, name, created_by, position_accuracy, substring(comments from 'Location: ([^,|]+), Canada'), lat, lon FROM core.occurrences WHERE is_active AND jurisdiction_id = 796 ORDER BY 1""")
S = [r for r in c.fetchall()]; assert all(r[5] is not None for r in S), "site without position"
X = xyz(np.array([float(r[5]) for r in S]), np.array([float(r[6]) for r in S])); DD, II = T.query(X, k=15)
rows, cnt = [], collections.Counter()
for (oid, name, by, acc, txt, la, lo), dd, ii, x in zip(S, DD, II, X):
    say = FIX.get((txt or "").strip(), (txt or "").strip()) or None
    if say and say not in J: cnt["province text not recognised: " + txt] += 1; say = None
    v = collections.Counter(P[i] for i, d in zip(ii, dd) if d <= 40); top = v.most_common(1)[0][0] if v else None; one = len(v) == 1 and sum(v.values()) >= 5; basis = new = ""
    if say and say in v: res, basis, new = "set", "text and position agree", say
    elif say == "Northwest Territories" and len(v) == 1 and top == "Nunavut": res, basis, new = "set", "text is the pre-1999 territory, position in Nunavut", "Nunavut"
    elif say: res = "disagree" if v else "text only, no place within 40 km"
    elif acc in ("REGIONAL",): res = "no text, position only a regional centre"
    elif acc:                                                  # approximate: every known place within 30 km must be in one province
        w = set(P[T.query_ball_point(x, 30)]); res, basis, new = ("set", "approximate position, 30 km around it all in one province", w.pop()) if len(w) == 1 else ("no text, approximate position near a border", "", "")
    elif one: res, basis, new = "set", "position only", top
    else: res = "no text, near a border or no places near"
    rows.append((oid, name, by, acc or "", say or "", "; ".join(f"{a} {b}" for a, b in v.items()), res, basis, new, la, lo)); cnt[res + (" | " + basis if basis else "")] += 1
print("position flags:", collections.Counter(r[3] for r in rows).most_common())
print("sites filed only under Canada:", len(rows)); [print(f"  {v:6,}  {k}") for k, v in cnt.most_common()]
print("by province:", collections.Counter(r[8] for r in rows if r[6] == "set").most_common())
[print("  ", r[0], r[1], "|", r[6], "| text:", r[4], "| places:", r[5], "|", r[9], r[10], r[2]) for r in rows if r[6] != "set"]
with open(BK if MODE == "--apply" else os.path.join(HERE, "canada_provinces_review_20261227.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow("occurrence_id name created_by position_accuracy text_province neighbours result basis province lat lon".split()); w.writerows(rows)
if MODE == "--dry": print("DRY RUN: nothing written"); sys.exit()
execute_values(c, "UPDATE core.occurrences o SET jurisdiction_id=v.j, modified_by='%s', modified_date=now() FROM (VALUES %%s) v(i,j) WHERE o.occurrence_id=v.i AND o.jurisdiction_id=796" % TAG, [(r[0], J[r[8]]) for r in rows if r[6] == "set"], page_size=5000)
assert c.rowcount == sum(r[6] == "set" for r in rows); con.commit(); print("SET", c.rowcount)
