"""Rare-earth flow network for the supply-chain simulator (/tools/risk, Simulator tab, and the flow_simulation chat tool).

Unit: kt of magnet rare-earth oxide equivalent (Nd, Pr, Dy, Tb - the IEA "Magnet rare earth elements" basket), per year.
Stages (nodes are countries or groups at a stage):
  mine     IEA GCMO 2026 mining by country (markets.iea_cm_supply, base case)               RECORDED
  refine   IEA GCMO 2026 refining (separation) by country                                    RECORDED
  magnet   NdFeB magnet making, shares by country                                            ASSUMED (industry estimates, China ~90%)
  use      consuming regions (where magnets are used to make motors, turbines, electronics)  DERIVED from BACI magnet trade
Edges (annual kt):
  mine->refine     domestic first (min of the two); each country's surplus goes to countries short of feed in proportion to its
                   2022-24 BACI exports of rare-earth compounds/metals (HS 284690, 280530, 284610) by TONNES - ore and mixed
                   concentrates travel under these codes (Myanmar->China, Laos->China, USA->China, Australia->Malaysia). With no
                   trade to a short country the surplus is split by shortfall. The rest of the refiners' feed that mines do not
                   cover is an 'unallocated feed' node (stocks, recycling, unreported mining).
  refine->magnet   same rule, weights by BACI VALUE of the same codes (separated oxides and metals are the valuable part).
  magnet->use      each magnet maker keeps a share at home and exports the rest to regions in proportion to its 2022-24 BACI exports
                   of HS 850511 (permanent magnets of metal) by tonnes, leaving out flows under US$10/kg (not NdFeB). Exported REO =
                   tonnes x 0.31 (NdFeB rare-earth content), capped at 90% of the maker's output.
Horizons 2025 (base), 2030, 2035, 2040: IEA base-case mine and refining structure for that year; magnet shares and trade weights fixed.
Magnets inside finished goods (motors, EVs, turbines) are NOT traced: China's home use includes magnets it exports inside products.

Tables (rebuilt each run): markets.flow_nodes, markets.flow_edges (network = 'ree_magnet').
Usage: python build_flow_network_ree.py [--dry]
"""
import os, sys, collections
import psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {}
for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
    l = l.strip()
    if l and not l.startswith("#") and "=" in l:
        k, v = l.split("=", 1); ENV[k.strip()] = v.strip().strip('"').strip("'")

NET = "ree_magnet"
YEARS = [2025, 2030, 2035, 2040]
TRADE_YEARS = (2022, 2024)
REE_CODES = ("284690", "280530", "284610")
MAGNET_CODE = "850511"
NDFEB_REO = 0.31
MIN_MAGNET_USD_KG = 10.0
MAX_EXPORT_FRAC = 0.90
EU27 = {"AUT", "BEL", "BGR", "HRV", "CYP", "CZE", "DNK", "EST", "FIN", "FRA", "DEU", "GRC", "HUN", "IRL", "ITA", "LVA", "LTU", "LUX", "MLT", "NLD", "POL", "PRT", "ROU", "SVK", "SVN", "ESP", "SWE"}

# magnet-making shares (%), curated: China ~90% of sintered NdFeB (IEA GCMO 2024-26, Adamas/industry estimates); Japan the main other maker;
# small plants in the EU (Germany, Slovenia, Estonia), Vietnam and the Philippines (Japanese-owned), USA (restarting), others.
# Later horizons: ASSUMED shift to announced plants outside China (USA: MP Materials 10X, Noveon, eVAC, Vulcan; EU: Neo Narva, Germany/Slovenia;
# Vietnam, Korea). These are scenario assumptions, not IEA figures.
MAGNET_SHARE_BY_YEAR = {
    2025: {"CHN": 90.0, "JPN": 6.0, "EU": 1.5, "VNM": 1.0, "PHL": 0.5, "USA": 0.5, "KOR": 0.0, "OTH": 0.5},
    2030: {"CHN": 85.0, "JPN": 6.0, "EU": 2.0, "VNM": 1.5, "PHL": 0.5, "USA": 4.0, "KOR": 0.5, "OTH": 0.5},
    2035: {"CHN": 80.0, "JPN": 6.0, "EU": 4.0, "VNM": 2.0, "PHL": 0.5, "USA": 6.0, "KOR": 1.0, "OTH": 0.5},
    2040: {"CHN": 80.0, "JPN": 6.0, "EU": 4.0, "VNM": 2.0, "PHL": 0.5, "USA": 6.0, "KOR": 1.0, "OTH": 0.5},
}
# consuming regions (everything else is 'OTH')
USE_REGIONS = ["CHN", "EU", "USA", "JPN", "KOR", "IND", "VNM", "MEX", "THA", "PHL", "OTH"]
NAMES = {"CHN": "China", "MMR": "Myanmar", "USA": "United States", "AUS": "Australia", "LAO": "Laos", "MYS": "Malaysia", "FRA": "France",
         "VNM": "Vietnam", "JPN": "Japan", "EU": "European Union", "PHL": "Philippines", "KOR": "South Korea", "IND": "India", "MEX": "Mexico",
         "THA": "Thailand", "OTH": "Rest of world", "FEED": "Unallocated feed (stocks, recycling, unreported mining)"}
SRC_IEA = "IEA Global Critical Minerals Outlook 2026, base case (CC BY 4.0)"
SRC_BACI = "CEPII BACI (version 202601, HS12) 2022-24 average, Etalab Open Licence 2.0"


def connect():
    return psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"],
                            password=ENV["LITHODAT_DB_PASSWORD"])


def grp_refine(iso):  # refining / mining node ids: IEA-named countries, else OTH
    return iso


def grp_eu(iso):
    return "EU" if iso in EU27 else iso


def trade(cur, codes, measure):
    """{(exporter_iso3, importer_iso3): avg annual measure} over TRADE_YEARS for the given HS6 codes."""
    cur.execute(f"""SELECT e.iso3, i.iso3, sum(f.{measure}) / %s FROM markets.trade_flows f
                    JOIN markets.trade_countries e ON e.country_code = f.exporter_code JOIN markets.trade_countries i ON i.country_code = f.importer_code
                    WHERE f.hs6 = ANY(%s) AND f.year BETWEEN %s AND %s AND f.{measure} > 0 GROUP BY 1, 2""",
                (TRADE_YEARS[1] - TRADE_YEARS[0] + 1, list(codes), *TRADE_YEARS))
    return {(a, b): float(v) for a, b, v in cur.fetchall() if a and b}


def allocate(supply, need, weights, from_stage, to_stage, basis_word):
    """Domestic first, then each surplus to deficits by trade weights (else by deficit). Returns edges and the unmet need per node."""
    edges = []
    surplus, deficit = {}, {}
    for k in set(supply) | set(need):
        s, d = supply.get(k, 0.0), need.get(k, 0.0)
        dom = min(s, d)
        if dom > 0:
            edges.append((from_stage, k, to_stage, k, dom, "domestic", "Produced and used in the same country (assumed first call on home output)"))
        if s - dom > 1e-9: surplus[k] = s - dom
        if d - dom > 1e-9: deficit[k] = d - dom
    total_def = sum(deficit.values())
    if total_def <= 0:
        return edges, deficit, surplus
    # each surplus country: weights to deficit countries
    raw = collections.defaultdict(float)
    for a in surplus:
        w = {b: weights.get((a, b), 0.0) for b in deficit}
        tw = sum(w.values())
        for b in deficit:
            share = (w[b] / tw) if tw > 0 else deficit[b] / total_def
            raw[(a, b)] += surplus[a] * share
    # scale so no deficit is over-filled; spare surplus is re-spread over remaining deficits pro rata
    recv = collections.defaultdict(float)
    for (a, b), x in raw.items(): recv[b] += x
    flows = {}
    for (a, b), x in raw.items():
        f = x * min(1.0, deficit[b] / recv[b]) if recv[b] > 0 else 0.0
        flows[(a, b)] = f
    left_s = {a: surplus[a] - sum(f for (x, _), f in flows.items() if x == a) for a in surplus}
    left_d = {b: deficit[b] - sum(f for (_, y), f in flows.items() if y == b) for b in deficit}
    tot_ld = sum(v for v in left_d.values() if v > 1e-9)
    if tot_ld > 1e-9:
        for a, s in left_s.items():
            if s <= 1e-9: continue
            give = min(s, tot_ld)
            for b, d in left_d.items():
                if d > 1e-9: flows[(a, b)] = flows.get((a, b), 0.0) + give * d / tot_ld
        left_d = {b: deficit[b] - sum(f for (_, y), f in flows.items() if y == b) for b in deficit}
        left_s = {a: surplus[a] - sum(f for (x, _), f in flows.items() if x == a) for a in surplus}
    for (a, b), f in flows.items():
        if f > 1e-6:
            has = weights.get((a, b), 0.0) > 0
            edges.append((from_stage, a, to_stage, b, f, "trade_share" if has else "proportional",
                          f"{basis_word} (BACI {a}->{b} 2022-24)" if has else f"No recorded {a}->{b} trade: split by shortfall (assumed)"))
    return edges, {b: v for b, v in left_d.items() if v > 1e-6}, {a: v for a, v in left_s.items() if v > 1e-6}


def allocate_gross(supply, need, weights, from_stage, to_stage, basis_word):
    """Gross trade: each buyer's imports (its need beyond home supply, or all of it where trade shows imports from bigger suppliers) are split
    over exporters by trade weights FIRST - so a country short overall (China at refining) still exports what the trade records show - then the
    exporter's home buyers get what is left, and any gap is filled from remaining surpluses by the net rule."""
    edges, exports = [], collections.defaultdict(float)
    for b, nb in need.items():
        imp = nb - min(supply.get(b, 0.0), nb)
        w = {a: weights.get((a, b), 0.0) for a in supply if a != b}
        tw = sum(w.values())
        if imp <= 1e-9 or tw <= 0: continue
        for a, x in w.items():
            if x > 0: exports[(a, b)] = imp * x / tw
    # exporters cannot ship more than they make
    for a in supply:
        ex = sum(v for (x, _), v in exports.items() if x == a)
        if ex > supply[a] > 0:
            for k in [k for k in exports if k[0] == a]: exports[k] *= supply[a] / ex
    for (a, b), f in exports.items():
        if f > 1e-6: edges.append((from_stage, a, to_stage, b, f, "trade_share", f"{basis_word} (BACI {a}->{b} 2022-24)"))
    left_s = {a: supply[a] - sum(v for (x, _), v in exports.items() if x == a) for a in supply}
    left_n = {b: need[b] - sum(v for (_, y), v in exports.items() if y == b) for b in need}
    e2, unmet, spare = allocate(left_s, left_n, weights, from_stage, to_stage, basis_word)
    # merge duplicate edges
    m = collections.OrderedDict()
    for e in edges + e2:
        k = e[:4]
        if k in m: m[k] = k + (m[k][4] + e[4],) + m[k][5:]
        else: m[k] = e
    return list(m.values()), unmet, spare


def build_year(cur, year, t_ree_q, t_ree_v, t_mag, base_frac):
    cur.execute("""SELECT stage, coalesce(iso3, 'OTH'), value FROM markets.iea_cm_supply WHERE mineral = 'Magnet rare earth elements' AND year = %s
                   AND case_name = 'base case' AND row_kind IN ('country', 'rest_of_world')""", (year,))
    mine, ref = {}, {}
    for st, iso, v in cur.fetchall():
        (mine if st == "Mining" else ref)[iso] = float(v)
    nodes, edges = [], []
    for iso, v in mine.items(): nodes.append(("mine", iso, v, "recorded", SRC_IEA))
    for iso, v in ref.items(): nodes.append(("refine", iso, v, "recorded", SRC_IEA))
    # trade weights collapsed to the node ids used here (named IEA countries, else OTH)
    def collapse(t, ids_from, ids_to):
        out = collections.defaultdict(float)
        for (a, b), v in t.items():
            out[(a if a in ids_from else "OTH", b if b in ids_to else "OTH")] += v
        return out
    e1, unmet1, spare1 = allocate(mine, ref, collapse(t_ree_q, mine, ref), "mine", "refine", "Share of the surplus by recorded rare-earth compound/concentrate tonnes")
    edges += e1
    for b, v in unmet1.items():
        edges.append(("feed", "FEED", "refine", b, v, "balance", "Refinery feed not covered by IEA mine output: stocks, recycling, unreported mining"))
    if unmet1: nodes.append(("feed", "FEED", sum(unmet1.values()), "balance", "Balance: IEA refining minus allocated mine output"))
    # magnet makers: total = refining total (all magnet REE assumed to pass through magnet making)
    rt = sum(ref.values())
    mag = {k: rt * p / 100.0 for k, p in MAGNET_SHARE_BY_YEAR[year].items() if p > 0}
    for k, v in mag.items():
        nodes.append(("magnet", k, v, "assumed", "Curated magnet-making shares (China ~90% in 2025; IEA GCMO and industry estimates)" if year == 2025 else
                      "Assumed magnet-making shares for this horizon (announced plants outside China); not an IEA figure"))
    mag_ids = set(mag)
    t_rv = collections.defaultdict(float)
    for (a, b), v in t_ree_v.items():
        t_rv[(a if a in ref else "OTH", grp_eu(b) if grp_eu(b) in mag_ids else "OTH")] += v
    e2, unmet2, spare2 = allocate_gross(ref, mag, t_rv, "refine", "magnet", "Share of the surplus by recorded value of separated rare-earth oxides/metals")
    edges += e2
    # magnets -> use regions
    t_m = collections.defaultdict(float)
    for (a, b), (t, v) in t_mag.items():
        ga, gb = grp_eu(a), grp_eu(b)
        ga = ga if ga in mag_ids else "OTH"
        gb = gb if gb in USE_REGIONS else "OTH"
        if ga == gb: continue  # intra-EU trade is home use
        t_m[(ga, gb)] += t
    use = collections.defaultdict(float)
    for k, out in mag.items():
        exp_t = {b: t for (a, b), t in t_m.items() if a == k}
        exp_reo = sum(exp_t.values()) * NDFEB_REO / 1000.0
        # export share is worked out on 2025 output and held for later horizons (exports grow with output)
        if year == 2025 or k not in base_frac:
            base_frac[k] = min(MAX_EXPORT_FRAC, exp_reo / out) if out > 0 else 0.0
        frac = base_frac[k]
        home = out * (1 - frac)
        home_region = k if k in USE_REGIONS else "OTH"
        edges.append(("magnet", k, "use", home_region, home, "domestic" if k != "OTH" else "assumed",
                      f"Magnets used at home: output minus exports (export share {frac:.0%})"))
        use[home_region] += home
        tt = sum(exp_t.values())
        for b, t in exp_t.items():
            f = out * frac * t / tt
            if f > 1e-6:
                edges.append(("magnet", k, "use", b, f, "trade_share", f"Share of exports by recorded NdFeB-grade magnet tonnes (BACI HS 850511 {k}->{b} 2022-24, >= US$10/kg)"))
                use[b] += f
    for k, v in use.items(): nodes.append(("use", k, v, "derived", "Sum of magnet flows into the region"))
    return nodes, edges


def main():
    dry = "--dry" in sys.argv
    g = connect(); cur = g.cursor()
    t_ree_q = trade(cur, REE_CODES, "quantity_t")
    t_ree_v = trade(cur, REE_CODES, "value_kusd")
    # magnets: tonnes, keeping only exporter-importer pairs with unit value >= US$10/kg
    tq, tv = trade(cur, (MAGNET_CODE,), "quantity_t"), trade(cur, (MAGNET_CODE,), "value_kusd")
    t_mag = {k: (q, tv.get(k, 0.0)) for k, q in tq.items() if q > 0 and tv.get(k, 0.0) * 1000 / (q * 1000) >= MIN_MAGNET_USD_KG}
    all_nodes, all_edges, base_frac = [], [], {}
    for y in YEARS:
        n, e = build_year(cur, y, t_ree_q, t_ree_v, t_mag, base_frac)
        all_nodes += [(y,) + x for x in n]; all_edges += [(y,) + x for x in e]
        tot = collections.defaultdict(float)
        for x in n: tot[x[0]] += x[2]
        print(y, {k: round(v, 1) for k, v in tot.items()})
        for x in sorted(e, key=lambda r: -r[4])[:(80 if y == 2025 else 14)]: print("   ", x[0], x[1], "->", x[2], x[3], round(x[4], 2), x[5])
    if dry:
        print("dry run: nothing written"); return
    cur.execute("""CREATE TABLE IF NOT EXISTS markets.flow_nodes (network text, year int, stage text, node text, name text, kt numeric, basis text, source text,
                   PRIMARY KEY (network, year, stage, node))""")
    cur.execute("""CREATE TABLE IF NOT EXISTS markets.flow_edges (network text, year int, from_stage text, from_node text, to_stage text, to_node text,
                   kt numeric, basis text, note text, PRIMARY KEY (network, year, from_stage, from_node, to_stage, to_node))""")
    cur.execute("COMMENT ON TABLE markets.flow_nodes IS 'Supply-chain flow network nodes (kt/yr), built by gold_schema/build_flow_network_ree.py; basis recorded/assumed/derived/balance'")
    cur.execute("COMMENT ON TABLE markets.flow_edges IS 'Supply-chain flow network edges (kt/yr), built by gold_schema/build_flow_network_ree.py; basis domestic/trade_share/proportional/balance/assumed'")
    cur.execute("DELETE FROM markets.flow_nodes WHERE network = %s", (NET,)); cur.execute("DELETE FROM markets.flow_edges WHERE network = %s", (NET,))
    for y, st, k, v, b, s in all_nodes:
        cur.execute("INSERT INTO markets.flow_nodes VALUES (%s,%s,%s,%s,%s,%s,%s,%s)", (NET, y, st, k, NAMES.get(k, k), round(v, 4), b, s))
    for y, fs, fk, ts, tk, v, b, note in all_edges:
        cur.execute("INSERT INTO markets.flow_edges VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)", (NET, y, fs, fk, ts, tk, round(v, 4), b, note))
    cur.execute("GRANT SELECT ON markets.flow_nodes, markets.flow_edges TO cm_app_readonly")
    g.commit()
    print("written", len(all_nodes), "nodes,", len(all_edges), "edges")


if __name__ == "__main__":
    main()
