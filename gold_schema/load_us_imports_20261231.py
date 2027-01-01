"""Load monthly US imports of critical-mineral products (Census Bureau, Jan 2024 - Oct 2026) into interzona_cm.

  markets.us_import_products   one row per product: 10-digit codes, unit, and what its average import value may be used for
  markets.us_import_flows      value and quantity per product line, month and country of origin
  markets.us_import_monthly    view: monthly totals, average import value (only where allowed) and warning flags

Usage: python load_us_imports_20261231.py            -> trial: does everything in one transaction, prints checks, then undoes it
       python load_us_imports_20261231.py --commit   -> the same, and keeps it
Undo:  DROP VIEW markets.us_import_monthly; DROP TABLE markets.us_import_flows, markets.us_import_products;
       DELETE FROM core.data_sources WHERE source_system = 'US_CENSUS_IMPORTS';
Reads the files saved by census_trade_trial*_20261231.py --fetch; no download. Grades come from the rules in census_trade_trial2_20261231.py.
"""
import json, sys
from collections import Counter
from psycopg2.extras import execute_values
import census_trade_trial_20261231 as t
import census_trade_trial2_20261231 as t2
from load_gbase_grids_20261222 import connect

BY = "load_us_imports_20261231"
USE = {"A": "price guide", "B": "trend only", "C": "volumes only"}
OVERRIDE = {"Neodymium magnets (per piece)": ("C", "Counted in pieces, not weight: value and number of pieces only.")}
UNIT = {"CGM": ("kg", 0.001), "GM": ("kg", 0.001), "KG": ("kg", 1), "T": ("kg", 1000), "NO": ("pieces", 1), "KM3": ("thousand m3", 1)}
NOTE = {
 "Ferrovanadium": "About a quarter of the import value has no weight recorded and is left out of the average.",
 "Titanium sponge": "About 9 % of the import value has no weight recorded and is left out of the average.",
 "Magnesium, 99.8 %": "Most of the import value has no weight recorded.",
 "Tungsten concentrate (weight basis unconfirmed)": "The Census does not say whether the weight is gross or tungsten content.",
 "Ammonium tungstate (W content)": "Weight is tungsten content. Monthly averages were erratic in 2026.",
 "Germanium metal": "Monthly averages were erratic in 2026.",
 "Ferrochromium, high carbon": "Gross weight; the USGS price is per unit of chromium content.",
 "Ferroniobium": "Gross weight.",
 "Yttrium or scandium oxides": "Mixed yttrium and scandium products.",
 "Germanium dioxide": "Own code only since mid-2025; before that it was combined with zirconium dioxide.",
}
PGM = {"Palladium", "Rhodium", "Iridium", "Ruthenium"}
COMMODITY = [("Lithium", "Li"), ("Antimony", "Sb"), ("Graphite", "Graphite"), ("Synthetic spherical graphite", "Graphite"), ("Vanadium", "V"), ("Ferrovanadium", "V"),
 ("Gallium", "Ga"), ("Germanium", "Ge"), ("Indium", "In"), ("Hafnium", "Hf"), ("Rhenium", "Re"), ("Niobium", "Nb"), ("Ferroniobium", "Nb"), ("Tungsten", "W"),
 ("Ammonium tungstate", "W"), ("Cobalt", "Co"), ("Neodymium magnets", "REE"), ("Cerium", "Ce"), ("Lanthanum", "La"), ("Yttrium", "Y"), ("Rare earth", "REE"),
 ("Magnesium", "Mg"), ("Magnesia", "Magnesia"), ("Manganese", "Mn"), ("Ferromanganese", "Mn"), ("Silicomanganese", "Mn"), ("Uranium", "U"), ("Natural uranium", "U"),
 ("Enriched uranium", "U"), ("Tantalum", "Ta"), ("Titanium", "Ti"), ("Ilmenite", "Ti"), ("Chromium", "Cr"), ("Ferrochromium", "Cr"), ("Chromite", "Cr"), ("Silicon", "Si"),
 ("Bismuth", "Bi"), ("Tellurium", "Te"), ("Arsenic", "As"), ("Zirconium", "Zr"), ("Fluorspar", "Fluorite"), ("Barite", "Baryte"), ("Sodium borates", "B"),
 ("Helium", "Helium"), ("Palladium", "Pd"), ("Rhodium", "Rh"), ("Iridium", "Ir"), ("Ruthenium", "Ru")]
# Census country names that differ from markets.trade_countries
ISO = {"DEMOCRATIC REPUBLIC OF THE CONGO": "COD", "LIECHTENSTEIN": "LIE", "NAOERO": "NRU", "KOREA, SOUTH": "KOR", "VIETNAM": "VNM", "RUSSIA": "RUS", "TAIWAN": "TWN", "TURKEY": "TUR", "BOLIVIA": "BOL", "TANZANIA": "TZA", "LAOS": "LAO", "BURMA": "MMR",
 "UNITED KINGDOM": "GBR", "CZECH REPUBLIC": "CZE", "CONGO (KINSHASA)": "COD", "CONGO (BRAZZAVILLE)": "COG", "HONG KONG": "HKG", "MACEDONIA": "MKD", "NORTH MACEDONIA": "MKD",
 "MACAU": "MAC", "SWAZILAND": "SWZ", "ESWATINI": "SWZ", "COTE D'IVOIRE": "CIV", "SAINT LUCIA": "LCA", "ST LUCIA": "LCA", "MOLDOVA": "MDA", "BRUNEI": "BRN", "SYRIA": "SYR",
 "IRAN": "IRN", "VENEZUELA": "VEN", "BOSNIA AND HERZEGOVINA": "BIH", "KOSOVO": "XKX", "CAPE VERDE": "CPV", "MICRONESIA": "FSM", "TURKS AND CAICOS ISLANDS": "TCA",
 "SWITZERLAND": "CHE", "NORWAY": "NOR", "FRANCE": "FRA", "BELGIUM": "BEL", "INDIA": "IND", "SOUTH AFRICA": "ZAF", "DOMINICAN REPUBLIC": "DOM", "MONACO": "MCO"}
DDL = """
CREATE TABLE markets.us_import_products (
  product_id serial PRIMARY KEY, product text NOT NULL UNIQUE, commodity_id integer NOT NULL REFERENCES core.commodities(commodity_id),
  hs10_codes text[] NOT NULL, unit text NOT NULL, value_use text NOT NULL CHECK (value_use IN ('price guide','trend only','volumes only')),
  note text, usgs_series_id integer REFERENCES markets.price_series(series_id), source_system text NOT NULL REFERENCES core.data_sources(source_system),
  created_by text NOT NULL, created_date timestamptz NOT NULL DEFAULT now());
CREATE TABLE markets.us_import_flows (
  product_id integer NOT NULL REFERENCES markets.us_import_products(product_id), hs10 char(10) NOT NULL, hs10_description text, month date NOT NULL,
  census_country_code text NOT NULL, country_name text NOT NULL, country_iso3 char(3), value_usd numeric NOT NULL, quantity numeric,
  created_by text NOT NULL, created_date timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (hs10, month, census_country_code));
CREATE INDEX us_import_flows_product_month_idx ON markets.us_import_flows (product_id, month);
COMMENT ON TABLE markets.us_import_flows IS 'US imports for consumption, customs value (no freight or insurance), by country of origin. quantity NULL = none recorded. Census Bureau Data API; not endorsed or certified by the Census Bureau. Never use to identify a business.';
COMMENT ON COLUMN markets.us_import_products.value_use IS 'What the average import value may be used for: price guide = tracked the USGS annual price in 2024 and 2025; trend only = direction, not level; volumes only = never show an average value';
CREATE VIEW markets.us_import_monthly AS
WITH m AS (
  SELECT product_id, month, sum(value_usd) AS value_usd, sum(quantity) AS quantity, sum(value_usd) FILTER (WHERE quantity > 0) AS v_q, count(DISTINCT census_country_code) AS countries
  FROM markets.us_import_flows GROUP BY 1, 2),
a AS (SELECT m.*, v_q / nullif(quantity, 0) AS av, (SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY q.quantity) FROM m q WHERE q.product_id = m.product_id) AS med_q FROM m),
b AS (SELECT a.*, (SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY n.av) FROM a n WHERE n.product_id = a.product_id AND n.month <> a.month
        AND n.month BETWEEN a.month - interval '2 months' AND a.month + interval '2 months') AS near_av FROM a)
SELECT b.product_id, p.product, p.commodity_id, b.month, b.value_usd, b.quantity, p.unit, b.countries, p.value_use,
  CASE WHEN p.value_use <> 'volumes only' THEN round(b.av, 4) END AS avg_import_value_usd_per_unit,
  (b.quantity IS NULL OR b.quantity < 0.25 * b.med_q OR b.countries = 1) AS thin_month,
  coalesce(b.av > 1.75 * b.near_av OR b.av < b.near_av / 1.75, false) AS spike_month,
  round(1 - coalesce(b.v_q, 0) / nullif(b.value_usd, 0), 3) AS share_of_value_without_quantity, p.note
FROM b JOIN markets.us_import_products p USING (product_id);
COMMENT ON VIEW markets.us_import_monthly IS 'Monthly US imports per product. avg_import_value_usd_per_unit is an average import value, NOT a market price; it is empty for volumes-only products. thin_month = under 25 % of the median month quantity or one supplying country; spike_month = more than 1.75 times above or below the neighbouring months. Leave flagged months out of trends.';
GRANT SELECT ON markets.us_import_products, markets.us_import_flows, markets.us_import_monthly TO cm_app_readonly;
"""


def commodity(name):
    hit = [(len(a), b) for a, b in COMMODITY if name.startswith(a)]
    return max(hit)[1]


def main():
    grades = t2.grade()
    g, c = connect()
    try:
        c.execute("""insert into core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required, attribution_text, is_loaded, licence_status, caveats, evidence_date, is_active, created_by)
          values ('US_CENSUS_IMPORTS', 'U.S. Census Bureau', 'International Trade API: monthly US imports for consumption by 10-digit code and country, 2024-01 to 2026-10, selected critical-mineral products',
          'US government data; Census Data API terms of service', 'https://www.census.gov/data/developers/about/terms-of-service.html', true,
          'Source: U.S. Census Bureau, International Trade API. This product uses the Census Bureau Data API but is not endorsed or certified by the Census Bureau.', true,
          'API terms read 2026-12-31: they allow services that display and analyse the data and neither ban nor expressly mention commercial use; notice required; no identification of businesses.',
          'Average import values are not market prices. Figures are revised each year.', '2026-12-31', true, %s)""", (BY,))
        c.execute(DDL)
        c.execute("select coalesce(commodity_symbol, commodity_name), commodity_name, commodity_id from core.commodities where is_active")
        cid = {}
        for s, n, i in c.fetchall(): cid.setdefault(s, i); cid.setdefault(n, i)
        c.execute("select upper(country_name), iso3 from markets.trade_countries where iso3 is not null"); iso = dict(c.fetchall()); iso.update(ISO)
        rows, checks, noiso = [], [0, 0], Counter()
        for name, pre, codes, sid, _, _ in t2.T:
            det, tot = t.parse([json.load(open(t.path(pre, a), encoding="utf-8")) for a, _ in t.PERIODS])
            det = [d for d in det if d["I_COMMODITY"] in codes]; tot = {k: v for k, v in tot.items() if k[0] in codes}
            bad = t.check_totals(det, tot); checks[0] += len(tot); checks[1] += len(bad)
            us = {UNIT[d["UNIT_QY1"]][0] for d in det}; assert len(us) == 1, (name, us)
            gr, note = OVERRIDE.get(name, (grades[name], NOTE.get(name)))
            if name in PGM: note = "Weight is contained metal. Divide the value per kg by 32.1507 for dollars per troy ounce."
            label = name.replace(" (per piece)", "").replace(" (thousand m3)", "").replace(" (W content)", "").replace(" (weight basis unconfirmed)", "")
            c.execute("insert into markets.us_import_products (product, commodity_id, hs10_codes, unit, value_use, note, usgs_series_id, source_system, created_by) values (%s,%s,%s,%s,%s,%s,%s,'US_CENSUS_IMPORTS',%s) returning product_id",
                      (label, cid[commodity(name)], codes, us.pop(), USE[gr], note, sid, BY)); pid = c.fetchone()[0]
            for d in det:
                i = iso.get(d["CTY_NAME"].upper())
                if not i: noiso[d["CTY_NAME"]] += 1
                rows.append((pid, d["I_COMMODITY"], d["I_COMMODITY_SDESC"], d["time"] + "-01", d["CTY_CODE"], d["CTY_NAME"], i, d["val"], d["qty"] * UNIT[d["UNIT_QY1"]][1] or None, BY))
        execute_values(c, "insert into markets.us_import_flows (product_id, hs10, hs10_description, month, census_country_code, country_name, country_iso3, value_usd, quantity, created_by) values %s", rows, page_size=5000)
        print(f"\n{len(t2.T)} products, {len(rows)} country rows; Census totals agree on {checks[0] - checks[1]} of {checks[0]} product-months; countries without an ISO code: {dict(noiso) or 'none'}")
        assert checks[1] == 0
        def q(title, s):
            c.execute(s); print("\n" + title)
            for r in c.fetchall(): print("  ", *r, sep=" | ")
        q("use | products", "select value_use, count(*) from markets.us_import_products group by 1 order by 1")
        q("products and commodities", "select string_agg(p.product || ' > ' || k.commodity_name, '; ' order by p.product_id) from markets.us_import_products p join core.commodities k using (commodity_id)")
        q("view: rows, months, averages shown for volumes-only products (must be 0)", "select count(*), min(month), max(month), count(avg_import_value_usd_per_unit) filter (where value_use = 'volumes only') from markets.us_import_monthly")
        q("flags per use", "select value_use, count(*), count(*) filter (where thin_month), count(*) filter (where spike_month) from markets.us_import_monthly group by 1 order by 1")
        q("spike months for price guides and trends", "select product, string_agg(to_char(month,'YYYY-MM') || '=' || round(avg_import_value_usd_per_unit, 2), ', ' order by month) from markets.us_import_monthly where spike_month and value_use <> 'volumes only' group by 1 order by 1")
        q("sample", "select product, month, round(value_usd), round(quantity), unit, avg_import_value_usd_per_unit, countries, thin_month, spike_month from markets.us_import_monthly where product in ('Lithium carbonate','Cobalt metal','Palladium','Gallium metal') and month >= '2026-09-01' order by 1, 2")
        c.execute("explain analyze select * from markets.us_import_monthly"); print("\nview speed:", c.fetchall()[-1][0])
        if "--commit" in sys.argv: g.commit(); print("\nCOMMITTED")
        else: g.rollback(); print("\nTRIAL ONLY: everything undone")
    except BaseException: g.rollback(); raise
    finally: g.close()


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["--commit"]): sys.exit(__doc__)
    main()
