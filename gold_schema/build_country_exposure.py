"""Country exposure index: how exposed each importing country (and the EU-27 as a bloc) is to export controls and supplier concentration,
mineral by mineral, from what it actually imports. Feeds /tools/exposure, the heat map and the country_exposure chat tool.

For each importer x mineral stage (markets.risk_mineral_stages: the HS6 codes the stage is traded under) over CEPII BACI 2022-24 (average value):
  controlled_share  share of the importer's imports from exporters with export controls in force in 2024 on that product
                    (OECD inventory; the same measure list as the supply_risk tool), split into bans/quotas (hard) and other controls
                    (licensing, qualified-exporter lists)
  weighted_controls hard share x 1.0 + other-control share x 0.5
  supplier_hhi      concentration of the importer's own suppliers (0-1)
  top supplier and its share
  score (0-100)     round(100 x (0.6 x weighted_controls + 0.4 x supplier_hhi))  - an Interzona index, documented on the page
Mineral score = the highest stage score among stages with at least US$1 million a year of imports. Country score = mean of its mineral
scores (minerals with imports), plus the count of minerals scoring 50 or more.
EU-27: imports from outside the EU only (intra-EU trade is the single market). Gallium, germanium, indium and rhenium share HS codes with
other metals and are left out, as in the supply_risk tool. Measures after 2024 (e.g. China's 2025 rare-earth and magnet licensing) are not in
the OECD inventory and so not in the score; Stratellar records are not used.

score_2025        the same, also counting a short curated list of widely reported 2025 measures that the OECD inventory (to 2024) does not
                    hold (RECENT below; public announcements, each labelled; to be checked against the documents).
Tables (rebuilt each run): markets.country_exposure (importer x stage) and markets.country_exposure_summary (importer).
Usage: python build_country_exposure.py [--dry]
"""
import os, sys, collections
import psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {}
for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
    l = l.strip()
    if l and not l.startswith("#") and "=" in l:
        k, v = l.split("=", 1); ENV[k.strip()] = v.strip().strip('"').strip("'")

YEAR = 2024
CONTROL = ["Export prohibition", "Export quota", "Licensing requirement", "Qualified exporters list", "Domestic market obligation", "Captive mining"]
HARD = ["Export prohibition", "Export quota", "Domestic market obligation", "Captive mining"]
EU27 = ["AUT", "BEL", "BGR", "HRV", "CYP", "CZE", "DNK", "EST", "FIN", "FRA", "DEU", "GRC", "HUN", "IRL", "ITA", "LVA", "LTU", "LUX", "MLT", "NLD", "POL", "PRT", "ROU", "SVK", "SVN", "ESP", "SWE"]
GROUPED = {"gallium", "germanium", "indium", "rhenium"}
MIN_STAGE_KUSD = 1000.0      # US$1 million a year
MIN_COUNTRY_KUSD = 50000.0   # importers with at least US$50 million a year across all stages
W_CONTROLS, W_HHI = 0.6, 0.4
FORM = {"ore": "ores and concentrates", "intermediate": "intermediates", "refined": "refined / metal"}
# 2025 measures not in the OECD inventory (curated from public announcements; stage ids from markets.risk_mineral_stages). hard = ban or quota.
RECENT = {
    134: {"CHN": (False, "China: export licensing of seven medium and heavy rare earths and related products (MOFCOM/GAC announcement No. 18, April 2025)")},
    135: {"CHN": (False, "China: export licensing of magnets containing the controlled rare earths (MOFCOM/GAC announcement No. 18, April 2025)")},
    146: {"CHN": (False, "China: export licensing of tungsten products (MOFCOM/GAC announcement No. 10, February 2025)")},
    109: {"CHN": (False, "China: export licensing of bismuth products (MOFCOM/GAC announcement No. 10, February 2025)")},
    140: {"CHN": (False, "China: export licensing of tellurium products (MOFCOM/GAC announcement No. 10, February 2025)")},
    105: {"CHN": (False, "China: export licensing of antimony products (MOFCOM/GAC announcement No. 33, from September 2024)")},
    112: {"COD": (True, "DR Congo: cobalt export ban from February 2025, replaced by export quotas from October 2025")},
}
CREDIT = ("CEPII BACI (version 202601, HS12) 2022-24, Etalab Open Licence 2.0; OECD Inventory of Export Restrictions on Industrial Raw Materials (2024); "
          "index by Interzona")


def main():
    dry = "--dry" in sys.argv
    g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
    cur = g.cursor()
    cur.execute("""SELECT s.id, s.mineral, m.label, s.trade_form, s.hs6, m.restriction_commodities FROM markets.risk_mineral_stages s JOIN markets.risk_minerals m USING (mineral)
                   WHERE cardinality(s.hs6) > 0 ORDER BY s.id""")
    stages = [r for r in cur.fetchall() if r[1] not in GROUPED]
    codes = sorted({h for r in stages for h in r[4]})
    cur.execute("""SELECT t.hs6, te.iso3, ti.iso3, sum(t.value_kusd) / 3.0 FROM markets.trade_flows t
                   JOIN markets.trade_countries te ON te.country_code = t.exporter_code JOIN markets.trade_countries ti ON ti.country_code = t.importer_code
                   WHERE t.hs6 = ANY(%s) AND t.year BETWEEN 2022 AND 2024 AND t.value_kusd > 0 GROUP BY 1, 2, 3""", (codes,))
    flows = collections.defaultdict(float)  # (hs6, exporter, importer) -> kUSD/yr
    for h, e, i, v in cur.fetchall():
        flows[(h, e or "TWN", i or "TWN")] += float(v)
    cur.execute("SELECT iso_code3, name FROM core.jurisdictions WHERE level = 'COUNTRY' AND iso_code3 IS NOT NULL")
    names = dict(cur.fetchall())
    names.update({"EU27": "European Union (EU-27)", "TWN": "Taiwan", "S19": "Taiwan (BACI: Other Asia, n.e.s.)", "USA": "United States", "GBR": "United Kingdom", "KOR": "South Korea", "RUS": "Russia", "COD": "DR Congo", "VNM": "Vietnam", "LAO": "Laos", "IRN": "Iran", "TUR": "Türkiye", "CZE": "Czechia", "BOL": "Bolivia", "VEN": "Venezuela", "TZA": "Tanzania", "SYR": "Syria", "MDA": "Moldova", "PRK": "North Korea", "HKG": "Hong Kong"})

    # controls in force in 2024 per stage: exporter -> hard?
    ctl = {}
    for sid, mineral, label, form, hs6, rc in stages:
        cur.execute(f"""SELECT country_iso3, bool_or(measure_type = ANY(%s)) FROM markets.export_restrictions
                        WHERE commodity = ANY(%s) AND hs6 = ANY(%s) AND year = %s AND coalesce(direction_of_change, '') <> 'elimination' AND measure_type = ANY(%s) GROUP BY 1""",
                    (HARD, list(rc), list(hs6), YEAR, CONTROL))
        ctl[sid] = {iso: bool(h) for iso, h in cur.fetchall()}

    # imports per importer per stage: exporter -> value
    def stage_imports(hs6, imp_set, eu):
        by = collections.defaultdict(float)
        for (h, e, i), v in flows.items():
            if h in hs6 and i in imp_set and not (eu and e in EU27) and e not in imp_set:
                by[e] += v
        return by

    importers = sorted({i for (_, _, i) in flows})
    rows, summary = [], []
    targets = [(i, {i}, False) for i in importers] + [("EU27", set(EU27), True)]
    # index flows by (hs6, importer) for speed
    idx = collections.defaultdict(list)
    for (h, e, i), v in flows.items():
        idx[(h, i)].append((e, v))
    for imp, imp_set, eu in targets:
        stage_rows = []
        for sid, mineral, label, form, hs6, rc in stages:
            by = collections.defaultdict(float)
            for h in hs6:
                for i in imp_set:
                    for e, v in idx.get((h, i), []):
                        if (eu and e in EU27) or e in imp_set and not eu:
                            continue
                        by[e] += v
            tot = sum(by.values())
            if tot < MIN_STAGE_KUSD:
                continue
            c = ctl[sid]
            hard = sum(v for e, v in by.items() if c.get(e) is True) / tot
            anyc = sum(v for e, v in by.items() if e in c) / tot
            soft = anyc - hard
            weighted = hard + 0.5 * soft
            hhi = sum((v / tot) ** 2 for v in by.values())
            top_e, top_v = max(by.items(), key=lambda x: x[1])
            score = round(100 * (W_CONTROLS * weighted + W_HHI * hhi))
            c25 = dict((e, h) for e, h in c.items())
            for e, (h, _) in RECENT.get(sid, {}).items():
                c25[e] = c25.get(e, False) or h
            hard25 = sum(v for e, v in by.items() if c25.get(e) is True) / tot
            any25 = sum(v for e, v in by.items() if e in c25) / tot
            score25 = round(100 * (W_CONTROLS * (hard25 + 0.5 * (any25 - hard25)) + W_HHI * hhi))
            recent_note = "; ".join(f"{t} ({100 * by.get(e, 0) / tot:.0f}% of these imports)" for e, (_, t) in RECENT.get(sid, {}).items() if by.get(e, 0) > 0) or None
            ctl_sup = sorted([(e, v) for e, v in by.items() if e in c], key=lambda x: -x[1])[:3]
            stage_name = "magnets" if hs6 == ["850511"] else FORM.get(form, form)
            stage_rows.append((imp, names.get(imp, imp), mineral, label, sid, stage_name, list(hs6), round(tot / 1000, 3), round(100 * anyc, 1), round(100 * hard, 1),
                               round(hhi, 3), top_e, names.get(top_e, top_e), round(100 * top_v / tot, 1),
                               "; ".join(f"{names.get(e, e)} {100 * v / tot:.0f}%{' (ban/quota)' if c[e] else ''}" for e, v in ctl_sup) or None, score,
                               round(100 * any25, 1), score25, recent_note))
        if not stage_rows:
            continue
        total_kusd = sum(r[7] for r in stage_rows) * 1000
        if total_kusd < MIN_COUNTRY_KUSD and imp != "EU27":
            continue
        rows += stage_rows
        def summ(col):
            best = {}
            for r in stage_rows:
                if r[2] not in best or r[col] > best[r[2]][col]:
                    best[r[2]] = r
            sc = [r[col] for r in best.values()]
            top3 = sorted(best.values(), key=lambda r: -r[col])[:3]
            return round(sum(sc) / len(sc), 1), sum(1 for x in sc if x >= 50), len(sc), "; ".join(f"{r[3]} {r[col]}" for r in top3)
        a, b = summ(15), summ(17)
        summary.append((imp, names.get(imp, imp), a[0], a[1], a[2], round(total_kusd / 1000, 1), a[3], b[0], b[1], b[3]))
    summary.sort(key=lambda r: -r[2])
    print(len(summary), "importers,", len(rows), "importer-stage rows")
    for s in summary[:12]: print("  ", s)
    for s in [x for x in summary if x[0] in ("EU27", "USA", "JPN", "KOR", "IND", "CHN", "GBR", "DEU")]: print("  *", s)
    if dry:
        print("dry run: nothing written"); return
    cur.execute("DROP TABLE IF EXISTS markets.country_exposure; DROP TABLE IF EXISTS markets.country_exposure_summary")
    cur.execute("""CREATE TABLE markets.country_exposure (importer text, importer_name text, mineral text, mineral_label text, stage_id int, stage text, hs6 text[],
                   imports_usd_m numeric, controlled_share_pct numeric, ban_quota_share_pct numeric, supplier_hhi numeric, top_supplier text, top_supplier_name text,
                   top_supplier_share_pct numeric, controlled_suppliers text, score int, controlled_share_2025_pct numeric, score_2025 int, measures_2025 text,
                   PRIMARY KEY (importer, stage_id))""")
    cur.execute("""CREATE TABLE markets.country_exposure_summary (importer text PRIMARY KEY, importer_name text, mean_score numeric, minerals_50_plus int, minerals_imported int,
                   imports_usd_m numeric, most_exposed text, mean_score_2025 numeric, minerals_50_plus_2025 int, most_exposed_2025 text)""")
    cur.executemany("INSERT INTO markets.country_exposure VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", rows)
    cur.executemany("INSERT INTO markets.country_exposure_summary VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", summary)
    cur.execute("COMMENT ON TABLE markets.country_exposure IS %s", ("Country exposure index by importer x mineral stage (score 0-100 = 100 x (0.6 x (ban/quota share + 0.5 x other-control share) + 0.4 x supplier HHI)); built by gold_schema/build_country_exposure.py. " + CREDIT,))
    cur.execute("COMMENT ON TABLE markets.country_exposure_summary IS %s", ("Country exposure index summary per importer (mean of mineral scores, minerals scoring 50+); built by gold_schema/build_country_exposure.py. " + CREDIT,))
    cur.execute("GRANT SELECT ON markets.country_exposure, markets.country_exposure_summary TO cm_app_readonly")
    g.commit()
    print("written")


if __name__ == "__main__":
    main()
