"""Critical-mineral mining and exploration companies per country, for the 'Companies' measure of the World coverage map (user's definition, 28 Dec 2026).
core.country_companies: one row per company and country, with role flags.
  mining      = named owner or operator of a critical-mineral MINE there that is not recorded as closed or inactive, or company of a producing (or mothballed) critical-mineral project
  exploration = company of a critical-mineral mine or project there at exploration or development stage, or named on a Saskatchewan critical-mineral deposit record AND held in core.companies (that register also names companies long gone)
Critical = core.commodities.is_critical_mineral (USGS 2025 list; coal, iron and gold are not on it here) plus bauxite, the ore of aluminium.
Gold mines whose only critical mineral is by-product silver are left out. Plants-only owners, cement makers, funds, governments, artisanal and unnamed owners are left out.
Drill-hole operators of South Australia and Nova Scotia are NOT used: undated or old, so many no longer exist.
Then fills companies / mining_companies / exploration_companies in core.country_coverage.      --dry | --apply      Re-run after ownership or project loads and after build_country_coverage.py."""
import collections, csv, os, re, sys, time, unicodedata
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from load_gbase_grids_20261222 import connect
from psycopg2.extras import execute_values
MODE = [a for a in ("--dry", "--apply") if a in sys.argv]; assert len(MODE) == 1, __doc__
MODE = MODE[0]; t0 = time.time(); con, c = connect(); con.rollback(); con.autocommit = False
if MODE == "--dry": con.set_session(readonly=True)
c.execute("SET statement_timeout = '90s'")
GENERIC = re.compile(r"^(private( .*)?|govern?ment( .*)?|\(\d+ shares?\)|state([- ]owned)?( .*)?|others?|unknown.*|ministry .*|(local )?artisan.*|asm|various.*|undisclosed.*|unnamed.*|unspecified.*|not (available|known|reported).*|n/?a|none|"
                     r".*\binvestors?\b.*|other .*|.*\b(gvt|authority)\b.*|local .*|small[- ]?scale.*|individuals?.*|numerous.*|several.*|multiple.*|cooperatives?|public|.*\bgovernment of\b.*|province of .*|department of .*|.* government|.*\b(funds?|pension|insurance|trust|bank|scheme|empowerment|employees?|cement|cooperatives?)\b.*|geological survey.*|crown|tbd|-+)$", re.I)
SUF = re.compile(r"\b(inc|incorporated|ltd|limited|llc|plc|corp|corporation|company|co|sa|ag|gmbh|nv|n v|bv|pty|spa|ab|asa|oy|oyj|sarl|sas|srl|jsc|pjsc|ojsc|ooo|llp|lp|bhd|sdn|tbk|pt|cv|c v|de|the|group|s a|s p a|nl|proprietary|holdings?|crop)\b")
fold = lambda n: "".join(ch for ch in unicodedata.normalize("NFKD", n) if not unicodedata.combining(ch))
norm = lambda n: " ".join(SUF.sub(" ", re.sub(r"[^\w\s]", " ", re.sub(r"\([^)]*\)|\d+(\.\d+)?\s*%", " ", fold(n).lower().replace("&", " and ").replace(".", "")))).split())
STAGE = lambda s: ("closed" if re.match(r"(inactive|closed|c$)", s or "", re.I) else "dev" if re.match(r"(in dev|dev|constr|uc$|u$|planned)", s or "", re.I) else "mine")
c.execute("SELECT adm0_a3, iso_a3, lower(name), lower(name_long) FROM core.country_boundaries"); B = {}
for a3, iso, n, nl in c.fetchall():
    for k in (iso, n, nl): B.setdefault(k, a3) if k else None
c.execute("""SELECT j.jurisdiction_id, (x.cj).iso_code3, lower((x.cj).name) FROM core.jurisdictions j LEFT JOIN core.jurisdictions p ON p.jurisdiction_id = j.parent_jurisdiction_id
             JOIN LATERAL (SELECT CASE WHEN j.level = 'COUNTRY' THEN j ELSE p END AS cj) x ON true""")
J = {j: B.get(iso) or B.get(n) for j, iso, n in c.fetchall()}
c.execute("SELECT company_id, name FROM core.companies WHERE is_active"); CO = dict(c.fetchall()); BYNAME = {}
for i, n in CO.items(): BYNAME.setdefault(norm(n), i)
rows, lost = [], collections.Counter()          # (a3, name, company_id, role, mineral, source)
c.execute("""SELECT o.jurisdiction_id, w.owner_name, w.company_id, f.facility_status, m.commodity_name, w.source_system, o.country_name, o.occurrence_id
             FROM core.occurrence_ownership w JOIN core.occurrences o USING (occurrence_id) JOIN core.facility_capacity f ON f.occurrence_id = o.occurrence_id AND f.is_active
             JOIN core.commodities m ON m.commodity_id = f.commodity_id AND (m.is_critical_mineral OR m.commodity_name ILIKE 'bauxite%%')
             WHERE w.is_active AND o.is_active AND (f.feature_type ~* '^(mines|brine|m$|mp$|b$)')
               AND NOT (m.commodity_name = 'Ag' AND EXISTS (SELECT 1 FROM core.occurrence_commodities a JOIN core.commodities g USING (commodity_id) WHERE a.occurrence_id = o.occurrence_id AND a.is_active AND g.commodity_name = 'Au')
                        AND NOT EXISTS (SELECT 1 FROM core.facility_capacity f2 JOIN core.commodities m2 USING (commodity_id) WHERE f2.occurrence_id = o.occurrence_id AND f2.is_active AND m2.is_critical_mineral AND m2.commodity_name <> 'Ag'))""")
for j, n0, cid, st, m, src, cn, oid in c.fetchall():
    s = STAGE(st)
    if s == "closed": lost["closed mine rows"] += 1; continue
    # "Atico Mining Corp., 90%, and Minera El Roble S.A." names two owners
    for n in re.split(r",?\s*\d+(?:\.\d+)?\s*%\s*[,;]?\s*(?:and\s+)?", n0 or ""):
        if n.strip(" ,;"): rows.append((J.get(j) or B.get((cn or "").lower()), n.strip(" ,;"), cid, "mining" if s == "mine" else "exploration", m, src))
c.execute("""SELECT p.jurisdiction_id, p.company_id, p.status, m.commodity_name FROM core.projects p JOIN core.commodities m ON m.commodity_id = p.primary_commodity_id AND m.is_critical_mineral
             WHERE p.is_active AND p.company_id IS NOT NULL AND p.asset_type IN ('PROJECT','MINE') AND coalesce(p.status,'') <> 'PAST_PRODUCER'""")
for j, cid, st, m in c.fetchall():
    if cid in CO: rows.append((J.get(j), CO[cid], cid, "mining" if st in ("PRODUCER", "CARE_AND_MAINTENANCE") else "exploration", m, "projects"))
c.execute("""SELECT o.jurisdiction_id, substring(o.comments from 'Company \\(SMDI\\): ([^;|]+)'), array_agg(DISTINCT m.commodity_name) FROM core.occurrences o JOIN core.occurrence_commodities oc ON oc.occurrence_id = o.occurrence_id AND oc.is_active
             JOIN core.commodities m ON m.commodity_id = oc.commodity_id AND m.is_critical_mineral WHERE o.is_active AND o.comments LIKE '%%Company (SMDI): %%' AND coalesce(o.status,'') <> 'PAST_PRODUCER' GROUP BY o.occurrence_id""")
for j, names, ms in c.fetchall():
    for n in re.split(r",\s*(?!(?:inc|ltd|limited|llc|corp)\b)", names or "", flags=re.I):
        hit = BYNAME.get(norm(n))
        if not hit: lost["Saskatchewan names not held as a company"] += 1; continue
        for m in ms: rows.append((J.get(j), n.strip(" ."), hit, "exploration", m, "SASK_SMDI"))
out = {}; dropped = collections.Counter()
for a3, n, cid, role, m, src in rows:
    n = " ".join((n or "").split()).strip(" ,;])")
    if n.count("(") > n.count(")"): n = n + ")" if not n.endswith("(") else n[:-1].strip()
    if not a3: lost["no country"] += 1; continue
    if not n or GENERIC.match(n): dropped[n] += 1; continue
    k = norm(n) or n.lower(); cid = cid or BYNAME.get(k)
    r = out.setdefault((a3, f"id:{cid}" if cid else k), {"names": collections.Counter(), "cid": cid, "roles": set(), "min": set(), "src": set()})
    r["names"][CO[cid] if cid in CO else n] += 1; r["roles"].add(role); r["min"].add(m); r["src"].add(src)
per = collections.defaultdict(lambda: [0, 0, 0])
for (a3, _), r in out.items(): p = per[a3]; p[0] += 1; p[1] += "mining" in r["roles"]; p[2] += "exploration" in r["roles"]
print("company-country rows", len(out), "| distinct companies", len({k for _, k in out}), "| countries", len(per), "| left out:", dict(lost))
print("generic owners left out:", dropped.most_common(30))
print("country: all / mining / exploration", [(a, *per[a]) for a in sorted(per, key=lambda a: -per[a][0])[:25]])
with open(os.path.join(HERE, "country_companies_review.csv"), "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f); w.writerow(["a3", "company", "company_id", "roles", "minerals", "sources", "key"])
    for (a3, k), r in sorted(out.items()): w.writerow([a3, r["names"].most_common(1)[0][0], r["cid"], "+".join(sorted(r["roles"])), " ".join(sorted(r["min"])), " ".join(sorted(r["src"])), k])
if MODE == "--dry": con.rollback(); print("DRY RUN: nothing written", round(time.time() - t0), "s"); sys.exit()
c.execute("""CREATE TABLE IF NOT EXISTS core.country_companies (adm0_a3 text NOT NULL, company_key text NOT NULL, company_name text NOT NULL, company_id integer, is_mining boolean NOT NULL, is_exploration boolean NOT NULL,
             minerals text[], sources text[], updated_at timestamptz DEFAULT now(), PRIMARY KEY (adm0_a3, company_key))""")
c.execute("DELETE FROM core.country_companies")
execute_values(c, "INSERT INTO core.country_companies (adm0_a3, company_key, company_name, company_id, is_mining, is_exploration, minerals, sources) VALUES %s",
               [(a3, k, r["names"].most_common(1)[0][0], r["cid"], "mining" in r["roles"], "exploration" in r["roles"], sorted(r["min"]), sorted(r["src"])) for (a3, k), r in out.items()], page_size=1000)
c.execute("GRANT SELECT ON core.country_companies TO cm_app_readonly")
c.execute("SELECT column_name FROM information_schema.columns WHERE table_schema='core' AND table_name='country_coverage'"); have = {r[0] for r in c.fetchall()}
for col in {"companies", "mining_companies", "exploration_companies"} - have: c.execute(f"ALTER TABLE core.country_coverage ADD COLUMN IF NOT EXISTS {col} bigint NOT NULL DEFAULT 0")
c.execute("""UPDATE core.country_coverage k SET companies = coalesce(x.n,0), mining_companies = coalesce(x.m,0), exploration_companies = coalesce(x.e,0)
             FROM core.country_coverage k2 LEFT JOIN (SELECT adm0_a3, count(*) n, count(*) FILTER (WHERE is_mining) m, count(*) FILTER (WHERE is_exploration) e FROM core.country_companies GROUP BY 1) x USING (adm0_a3)
             WHERE k2.adm0_a3 = k.adm0_a3"""); print("coverage rows updated", c.rowcount)
con.commit(); print("COMMITTED", round(time.time() - t0), "s")
