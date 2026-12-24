"""United States figures from the USGS Mineral Commodity Summaries 2026 data release -> markets schema (23 Dec 2026).

U.S. Geological Survey, https://doi.org/10.5066/P1WKQ63T (CC0 / U.S. public domain); files in D:/CriticalMineralsDB/USA/DATA_GOV.
  markets.mcs_us_statistics             production, imports, exports, consumption, prices, stocks, employment, net import reliance, 2021-2025 (all commodities)
  markets.us_import_sources             share of US imports by country, 2021-24 average (all commodities, by product form)
  markets.us_import_reliance            Figure 2: the 68 commodities the US relied on imports for in 2025
  markets.us_critical_minerals_summary  Tables 6 + 7: end uses, US output, consumption, reliance, leading producer
  markets.mineral_trade_measures        Tables 4 + 5: export controls by country (to 21 Nov 2025), US trade agreements
World tables of the same release are already in markets.supply_concentration (load_supply_concentration.py). Every series was compared with the PDF v1.3
(library document 56): the only revised value is in CORRECTIONS; the rest agree (differences are footnote marks run into numbers and trailing zeros).
  python load_mcs_us_20261223.py --dry | (none) | --undo
"""
import csv, os, re, sys
from psycopg2.extras import execute_values
from load_gbase_grids_20261222 import connect
sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__)); TAG = "mcs_us_20261223"; SRC = "USGS_MCS_2026_US"
D = "D:/CriticalMineralsDB/USA/DATA_GOV/696a75d5d4be0228872d3bf8 (%d).csv"
CORRECTIONS = {("Gypsum", "Production: Synthetic", "2023"): ("17,000", "PDF v1.3 gives 17,000 (estimated); CSV 16,600")}
CREDIT = "U.S. Geological Survey, 2026, Mineral commodity summaries 2026 (ver. 1.3, May 2026) and data release"

DDL = """
CREATE TABLE markets.mcs_us_statistics (source_row int PRIMARY KEY, chapter text NOT NULL, commodity text NOT NULL, statistic text NOT NULL, detail text, unit text, data_year int NOT NULL,
  value_text text, value numeric, value_kind text NOT NULL, is_critical boolean NOT NULL, notes text, chapter_note text, correction text, created_by text NOT NULL);
CREATE INDEX ON markets.mcs_us_statistics (commodity, statistic, data_year);
COMMENT ON TABLE markets.mcs_us_statistics IS 'US figures from USGS Mineral Commodity Summaries 2026 (all commodities, 2021-2025; 2025 is a USGS estimate). statistic: Production, Import, Export, Consumption, Price, Stock, Employment, Net import reliance, ... detail says which product or form: never add rows of different detail. value_text as published; value is the number, or the bound when value_kind is lower_bound (>50) or upper_bound (<25): quote value_text then. value_kind: number, zero, lower_bound, upper_bound, range, withheld (W, company data), na, net_exporter (E), less_than_half_unit (s), text. Same commodity names as markets.supply_concentration.';
CREATE TABLE markets.us_import_sources (source_row int PRIMARY KEY, chapter text NOT NULL, commodity text NOT NULL, product_form text, country text NOT NULL, period text NOT NULL,
  share_text text, share_pct numeric, share_kind text NOT NULL, is_critical boolean NOT NULL, notes text, created_by text NOT NULL);
CREATE INDEX ON markets.us_import_sources (commodity); CREATE INDEX ON markets.us_import_sources (country);
COMMENT ON TABLE markets.us_import_sources IS 'Share of US imports by country, average of 2021-24, USGS Mineral Commodity Summaries 2026. Shares add to 100 within one commodity + product_form; do not mix forms. country may be Other countries. Import source is where the shipment came from, not always where it was mined.';
CREATE TABLE markets.us_import_reliance (rank int PRIMARY KEY, commodity text NOT NULL, reliance_text text NOT NULL, reliance_pct numeric, reliance_kind text NOT NULL, main_sources text, notes text, created_by text NOT NULL);
COMMENT ON TABLE markets.us_import_reliance IS 'US net import reliance in 2025 as percent of apparent consumption (estimate), USGS Mineral Commodity Summaries 2026 Figure 2: the 68 commodities with notable reliance, highest first; main_sources 2021-24, descending. reliance_text may be a bound (>50): quote it as published. Commodities where the US is a net exporter are not listed: see markets.mcs_us_statistics (statistic Net import reliance, value_kind net_exporter), which also has 2021-2024.';
CREATE TABLE markets.us_critical_minerals_summary (mineral text PRIMARY KEY, end_uses text, end_use_note text, data_year int, unit text, primary_production text, secondary_production text, production_note text, apparent_consumption text,
  consumption_note text, net_import_reliance text, main_import_source text, import_source_note text, leading_producer text, leading_producer_output text, leading_producer_share_pct numeric, world_production text, world_note text, created_by text NOT NULL);
COMMENT ON TABLE markets.us_critical_minerals_summary IS 'One row per mineral on the 2025 US critical minerals list: main end uses (all 60) plus one row for the rare earths as a group; for 39 rows also the 2025 estimated US output, consumption, import reliance, main import source and the leading producing country. USGS Mineral Commodity Summaries 2026 Tables 6 and 7, text as published: W = withheld, NA = not available, E = net exporter.';
CREATE TABLE markets.mineral_trade_measures (measure_id serial PRIMARY KEY, measure_kind text NOT NULL, country text NOT NULL, measure text NOT NULL, scope text, signed_on text, source_url text, notes text, created_by text NOT NULL);
COMMENT ON TABLE markets.mineral_trade_measures IS 'measure_kind export_control: export bans, licences and similar mineral export controls by country as listed by USGS (data to 21 Nov 2025; lifted controls left out; NOT a complete or current legal list). measure_kind us_agreement: US critical-mineral trade agreements signed in 2025 (signed_on is a day or a month). USGS Mineral Commodity Summaries 2026 Tables 4 and 5. Say the as-of date when quoting.';
"""
TABLES = ["mcs_us_statistics", "us_import_sources", "us_import_reliance", "us_critical_minerals_summary", "mineral_trade_measures"]


def parse(v):
    s = (v or "").replace("\xa0", " ").strip().replace(",", "")
    if s == "": return None, "blank"
    if s in ("—", "–"): return 0, "zero"
    if re.fullmatch(r"\d*\.?\d+", s): return float(s), "number"
    if re.fullmatch(r"\?\d+", s): return -float(s[1:]), "number"   # minus sign lost in the CSV; the PDF has a minus (stockpile returns)
    if s in ("W", "NA", "E", "s"): return None, {"W": "withheld", "NA": "na", "E": "net_exporter", "s": "less_than_half_unit"}[s]
    if re.fullmatch(r"[<>]\d*\.?\d+", s): return float(s[1:]), "lower_bound" if s[0] == ">" else "upper_bound"
    if re.fullmatch(r"\d*\.?\d+ ?[–-] ?\d*\.?\d+", s): return None, "range"
    return None, "text"


def rd(n, enc="utf-8-sig"):
    with open(D % n, encoding=enc, newline="") as f: return [[(x or "").replace("\xa0", " ").strip() for x in r] for r in csv.reader(f)][1:]


def main():
    con, c = connect()
    c.execute("SET lock_timeout='15s'")
    if "--undo" in sys.argv:
        c.execute("DROP TABLE IF EXISTS " + ", ".join("markets." + t for t in TABLES)); c.execute("DELETE FROM core.data_sources WHERE source_system=%s", (SRC,)); con.commit(); print("UNDONE"); return
    c.execute(DDL); st, im, used = [], [], 0
    for i, r in enumerate(rd(15, "cp1252"), 2):
        ch, sec, com, country, stat, det, unit, yr, val, note, crit, other = r[:12]
        crit = crit == "Yes"
        if sec.startswith("Salient"):
            fix = CORRECTIONS.get((com, det, yr)); used += bool(fix); num, kind = parse(fix[0] if fix else val)
            st.append((i, ch, com, stat, det or None, unit or None, int(yr), fix[0] if fix else val or None, num, kind, crit, note or None, other or None, fix[1] if fix else None, TAG))
        elif sec == "Import Sources":
            num, kind = parse(val); im.append((i, ch, com, det or None, country, yr, val, num, kind, crit, note or None, TAG))
    assert used == len(CORRECTIONS) and len(st) == 4863 and len(im) == 720, (used, len(st), len(im))
    f2 = [(int(r[1]), r[2], r[3], *parse(r[3]), r[4], ("Talc and pyrophyllite together: 23 in the chapter table. " if r[2] == "TALC" else "85 is the granite-only figure; all dimension stone is 81 in the chapter table. " if r[2] == "STONE (DIMENSION)" else "") + r[5], TAG) for r in rd(1)]
    uses = {r[1]: (r[2], r[3] or None) for r in rd(13)}; t7 = {}
    for r in rd(14): t7[re.sub(r"\)9$", ")", r[3])] = r
    out, left = [], dict(t7)
    for m, (u, n) in uses.items():
        k = next((k for k in left if re.sub(r"\s*\(.*", "", k).lower() == m.lower() or (m, k) in ALIAS), None); r = left.pop(k) if k else None
        out.append((m, u, n, *((2025, r[2], r[4] or None, r[5] or None, r[6] or None, r[7] or None, r[8] or None, r[9] or None, r[10] or None, r[11] or None, r[12] or None, r[13] or None, parse(r[14])[0], r[15] or None, r[16] or None) if r else (None,) * 15), TAG))
    for k, r in left.items():
        out.append((k, None, None, 2025, r[2], r[4] or None, r[5] or None, r[6] or None, r[7] or None, r[8] or None, r[9] or None, r[10] or None, r[11] or None, r[12] or None, r[13] or None, parse(r[14])[0], r[15] or None, r[16] or None, TAG))
    tm = [("export_control", r[0], r[1], r[2], None, r[3], r[4], TAG) for r in rd(11)] + [("us_agreement", r[0], r[1], r[4], r[3], r[5], None, TAG) for r in rd(12)]
    execute_values(c, "INSERT INTO markets.mcs_us_statistics VALUES %s", st, page_size=1000); execute_values(c, "INSERT INTO markets.us_import_sources VALUES %s", im, page_size=1000)
    execute_values(c, "INSERT INTO markets.us_import_reliance VALUES %s", f2); execute_values(c, "INSERT INTO markets.us_critical_minerals_summary VALUES %s", out)
    execute_values(c, "INSERT INTO markets.mineral_trade_measures (measure_kind,country,measure,scope,signed_on,source_url,notes,created_by) VALUES %s", tm)
    c.execute("""INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required, attribution_text, is_loaded, licence_status, caveats, evidence_location, evidence_date)
                 VALUES (%s, 'U.S. Geological Survey', 'Mineral Commodity Summaries 2026 data release - United States statistics', 'CC0 1.0 / U.S. public domain', 'https://creativecommons.org/publicdomain/zero/1.0/', false, %s, true, 'OK', %s, %s, '2026-12-23')""",
              (SRC, CREDIT, "2025 values are USGS estimates; W values are withheld company data.", "https://www.sciencebase.gov/catalog/item/696a75d5d4be0228872d3bf8 (licence stated in the metadata xml)"))
    c.execute("GRANT SELECT ON " + ", ".join("markets." + t for t in TABLES) + " TO cm_app_readonly")
    print(len(st), len(im), len(f2), len(out), len(tm), "| Table 7 rows without a Table 6 name:", list(left), "| Table 6 without Table 7:", [x[0] for x in out if x[3] is None])
    c.execute("SELECT value_kind, count(*) FROM markets.mcs_us_statistics GROUP BY 1 ORDER BY 2 DESC"); print(c.fetchall())
    c.execute("SELECT DISTINCT value_text FROM markets.mcs_us_statistics WHERE value_kind='text'"); print(c.fetchall())
    if "--dry" in sys.argv: con.rollback(); print("DRY - rolled back")
    else: con.commit(); print("COMMITTED")


ALIAS = {("Aluminum", "Aluminum (bauxite)")}
if __name__ == "__main__": main()
