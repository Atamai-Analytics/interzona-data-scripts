"""TRIAL match of core.companies to GLEIF's Golden Copy (CC0; terms accepted by the user for Interzona.ai LLC on 29 Dec 2026). READ ONLY: writes a review CSV, never the database.
SURE  = same name apart from the legal form, exactly one live GLEIF record, country agrees (or, where we hold no country, the legal form / stock exchange does not contradict it) and the name has 2+ words
CHECK = anything weaker (several records, one-word name, country or legal form differs, closed entity, head office only from a lapsed record last updated before 2025, match only on an earlier/other name or after dropping Group/Holdings)
Usage: python gleif_match_dryrun.py <folder with lei2.csv.zip and rr.csv.zip>"""
import collections, csv, io, os, re, sys, time, unicodedata, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from load_gbase_grids_20261222 import connect
D = sys.argv[1]; t0 = time.time(); csv.field_size_limit(10**7)
LEGAL = {"inc", "incorporated", "ltd", "limited", "llc", "plc", "corp", "corporation", "company", "co", "sa", "ag", "gmbh", "nv", "bv", "pty", "proprietary", "spa", "ab", "asa", "oy", "oyj", "sarl", "sas", "srl", "jsc", "pjsc", "ojsc", "pao", "ooo", "llp", "lp", "bhd", "sdn", "tbk", "pt", "nl", "the", "se", "kgaa", "saa", "sab", "cv", "kk"}
LOOSE = LEGAL | {"group", "holdings", "holding", "international"}
def words(s):
    s = unicodedata.normalize("NFKD", re.sub(r"\([^)]*\)", " ", s or "")); s = "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
    s = re.sub(r"\b(\w)\.(?=\w\b)", r"\1", s.replace("&", " and ").replace("'", "")).replace(".", " ")
    s = re.sub(r"\bs a a?\b|\bn v\b|\bs p a\b", lambda m: m.group().replace(" ", ""), re.sub(r"[^\w\s]", " ", s)); return s.split()
strict = lambda s: " ".join(w for w in words(s) if w not in LEGAL)
loose = lambda s: " ".join(w for w in words(s) if w not in LOOSE)
con, c = connect(); con.rollback(); con.set_session(readonly=True)
c.execute("SELECT jurisdiction_id, parent_jurisdiction_id, level, name, iso_code FROM core.jurisdictions"); J = {r[0]: r[1:] for r in c.fetchall()}
def country(j):
    while j and J[j][1] != "COUNTRY" and J[j][0]: j = J[j][0]
    return (J[j][3], J[j][2]) if j else (None, None)
c.execute("SELECT company_id, name, short_name, ticker, exchange, parent_company_id, hq_jurisdiction_id, company_type FROM core.companies WHERE is_active ORDER BY 1"); CO = c.fetchall(); con.close()
S, L = collections.defaultdict(list), collections.defaultdict(list)
for r in CO:
    S[strict(r[1])].append(r[0]); L[loose(r[1])].append(r[0])
S.pop("", None); L.pop("", None)
hits = collections.defaultdict(list); n = 0; par = collections.defaultdict(dict)
z = zipfile.ZipFile(os.path.join(D, "rr.csv.zip")); rd = csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]), "utf-8", newline=""))
for r in rd:
    t = r["Relationship.RelationshipType"]
    if r["Relationship.RelationshipStatus"] == "ACTIVE" and t in ("IS_DIRECTLY_CONSOLIDATED_BY", "IS_ULTIMATELY_CONSOLIDATED_BY"): par[r["Relationship.StartNode.NodeID"]][t] = r["Relationship.EndNode.NodeID"]
want = {x for v in par.values() for x in v.values()}; pname = {}
print("parent links read", len(par), "%.0fs" % (time.time() - t0), flush=True)
QUICK = re.compile(r"([a-z0-9]{2,})(?=[\s,]|$)")  # plain first word: lets names that cannot match be skipped without tidying them
z = zipfile.ZipFile(os.path.join(D, "lei2.csv.zip")); rd = csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]), "utf-8", newline="")); H = next(rd); ix = {h: i for i, h in enumerate(H)}
g = lambda r, k: r[ix[k]] if k in ix else ""
oth = [i for h, i in ix.items() if re.match(r"Entity\.(Transliterated)?OtherEntityNames?\.(Transliterated)?OtherEntityName\.\d+$", h)]
firsts = {k.split()[0] for k in S} | {k.split()[0] for k in L}
for r in rd:
    n += 1; nm = r[ix["Entity.LegalName"]]
    if r[0] in want: pname[r[0]] = (nm, g(r, "Entity.HeadquartersAddress.Country"))
    for kind, v in [("legal", nm)] + [("other", r[k]) for k in oth if r[k]]:
        q = QUICK.match(v.lower())
        if q and q[1] not in firsts and q[1] not in LOOSE: continue
        s = strict(v)
        if not s or s.split()[0] not in firsts: continue
        how = "exact" if s in S else None; ids = S.get(s, [])
        if not ids: ids = L.get(loose(v), []); how = "loose"
        for i in ids:
            hits[i].append(dict(lei=r[ix["LEI"]], legal=nm, matched=v, kind=kind, how=how, hq=g(r, "Entity.HeadquartersAddress.Country"), city=g(r, "Entity.HeadquartersAddress.City"), region=g(r, "Entity.HeadquartersAddress.Region"),
                                law=g(r, "Entity.LegalJurisdiction"), ent=g(r, "Entity.EntityStatus"), reg=g(r, "Registration.RegistrationStatus"), upd=g(r, "Registration.LastUpdateDate")[:10], cat=g(r, "Entity.EntityCategory")))
print("records read", n, "other-name columns", len(oth), "%.0fs" % (time.time() - t0), flush=True)
FORM = {"inc": "inc", "incorporated": "inc", "corp": "corp", "corporation": "corp", "ltd": "ltd", "limited": "ltd", "plc": "plc", "llc": "llc", "lp": "lp"}
form = lambda s: {FORM[w] for w in words(s) if w in FORM}
EXC = {"ASX": "AU", "TSX": "CA", "TSXV": "CA", "CSE": "CA"}
out = []
for i, nm, sn, tk, ex, pc, hj, ct in CO:
    iso, cn = country(hj); hs = {h["lei"]: h for h in sorted(hits.get(i, []), key=lambda h: (h["how"] == "exact", h["kind"] == "legal"))}.values()
    live = [h for h in hs if h["ent"] == "ACTIVE" and h["cat"] not in ("BRANCH", "FUND")]; ex1 = [h for h in live if h["how"] == "exact" and h["kind"] == "legal"]
    agree = lambda h: None if not iso else iso in (h["hq"], h["law"][:2])
    if ex1 and iso and any(agree(h) for h in ex1): ex1 = [h for h in ex1 if agree(h)]
    w = strict(nm).split(); why = []
    if not hs: st = "NONE"; b = None
    else:
        b = (ex1 or live or list(hs))[0]
        if not live: why.append("only closed records")
        elif not ex1: why.append("earlier/other name" if b["kind"] == "other" else "only after dropping Group/Holdings/International")
        if len(ex1) > 1: why.append("%d records with this name" % len(ex1))
        if len(w) < 2: why.append("one-word name")
        if agree(b) is False: why.append("country differs")
        xc = EXC.get(re.split(r"[^A-Z]", ex or "")[0])
        if not iso and xc and xc not in (b["hq"], b["law"][:2]): why.append("exchange country differs")
        if not iso and re.search(r"\bpty\b", nm, re.I) and b["law"][:2] not in ("AU", "ZA"): why.append("legal form differs")
        if len(S[strict(nm)]) > 1: why.append("two of our companies share this name")
        fa, fb = form(nm), form(b["legal"])
        if fa and fb and fa != fb: why.append("legal form differs")
        if not hj and b["reg"] != "ISSUED" and b["upd"] < "2025": why.append("old record, not renewed")
        why = list(dict.fromkeys(why)); st = "CHECK" if why else "SURE"
    p = par.get(b["lei"], {}) if b else {}; q = p.get("IS_ULTIMATELY_CONSOLIDATED_BY") or p.get("IS_DIRECTLY_CONSOLIDATED_BY")
    out.append(dict(status=st, reason="; ".join(why), company_id=i, our_name=nm, ticker=tk, exchange=ex, company_type=ct, our_country=cn, has_hq=bool(hj), our_parent_id=pc, n_records=len(hs), **({k: b[k] for k in ("lei", "legal", "matched", "how", "hq", "city", "region", "law", "ent", "reg", "upd")} if b else {}),
                    parent_lei=q, parent_name=pname.get(q, ("", ""))[0], parent_country=pname.get(q, ("", ""))[1]))
F = os.path.join(HERE, "data", "gleif_match_trial_20261229.csv"); keys = list(dict.fromkeys(k for o in out for k in o))
with open(F, "w", newline="", encoding="utf-8-sig") as f: wr = csv.DictWriter(f, keys); wr.writeheader(); wr.writerows(sorted(out, key=lambda o: (("SURE", "CHECK", "NONE").index(o["status"]), o["our_name"])))
C = collections.Counter
print("status", C(o["status"] for o in out)); print("no head office now", C(o["status"] for o in out if not o["has_hq"]))
print("parent found", C(o["status"] for o in out if o["parent_name"])); print("reasons", C(o["reason"] for o in out if o["status"] == "CHECK").most_common(15))
print("lapsed among sure", sum(o.get("reg") != "ISSUED" for o in out if o["status"] == "SURE"), "| %.0fs" % (time.time() - t0)); print(F)
