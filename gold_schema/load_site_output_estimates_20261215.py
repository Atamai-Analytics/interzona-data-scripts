"""Site output estimates for conflict-exposed and unlisted producing sites (15 Dec 2026).

Fills the gaps found by the Phase 2 coverage check (D:/CriticalMineralsDB/Documents/Risk_Analysis/Phase2_site_coverage_20261215.md):
producing sites whose output is not in the USGS facility capacity lists but matters for "share of supply near conflict".
Creates core.site_output_estimates (one row per site and mineral: reported output or a low-high range, share of USGS 2025
world mine output, method, sources, confidence), adds Man Maw (Wa State tin) as an occurrence, and corrects Bisie (status,
position) and Bougouni (status). Figures are taken from cited public sources and restated as numbers; nothing is copied.

Usage: python load_site_output_estimates_20261215.py [--dry] | --undo
After a load or undo run:  python load_ucdp_ged_20261214.py --derive   (Man Maw and Bisie's new position need conflict rows)
"""
import sys, json, psycopg2

DRY, UNDO = "--dry" in sys.argv, "--undo" in sys.argv
TAG = "migration_site_output_20261215"
ENV = {}
for line in open(r"C:\Users\dean\claude_lithosurfer\lithosurfer-work\.env", encoding="utf-8"):
    if "=" in line and not line.startswith("#"):
        k, v = line.strip().split("=", 1); ENV[k] = v.strip().strip('"')

LI_PER_LI2O = 0.4645  # Li / Li2O mass ratio

# Corrections to existing occurrences: (occurrence_id, old values for --undo, new values)
BISIE, BOUGOUNI = 1423540, 1199365
FIXES = {
    BISIE: {"old": {"status": "FEASIBILITY", "position_accuracy": "REGIONAL", "lon": 27.71, "lat": -1.06},
            "new": {"status": "PRODUCER", "position_accuracy": "MAP_READ", "lon": 27.733, "lat": -1.033},
            "why": "Bisie (Alphamin) has produced since 2019; position from Wikipedia 'Bisie' (1 deg 2 min S, 27 deg 44 min E), site-level, approximate."},
    BOUGOUNI: {"old": {"status": "EXPLORATION"}, "new": {"status": "PRODUCER"},
               "why": "Kodal's Bougouni lithium mine produced its first spodumene concentrate in February 2025 and exported from late 2025."},
}

MAN_MAW = dict(
    name="Man Maw tin mine (Wa State)", lon=98.96667, lat=22.96667,
    district="Mongmao Township, Wa Self-Administered Division, Shan State, Myanmar (United Wa State Army area)",
    style="Tin (cassiterite) mining district, about 200 km2, run under the United Wa State Army",
    comments=("Man Maw, the main tin mining district of Myanmar's Wa State, in Mongmao Township about 90 km by road north-west of "
              "Pangkham (Panghsang). Supplies nearly all of Myanmar's tin (Crisis Group); about 70% of Myanmar's ~40,000 t contained "
              "tin in 2022 and 7-8% of world mine supply (Reuters column, mining.com); Wa State 95% of Myanmar tin (USGS NMIC, cited by "
              "The Irrawaddy). Mining was suspended from August 2023 and resumed in 2026 (Jakarta Post / Malay Mail, Sept 2026). "
              "Position: approximate, Mongmao town (Wikipedia 'Mongmao', 22 deg 58 min N, 98 deg 58 min E); the mine's own coordinates "
              "were not found. Source: Interzona compilation of published facts (INTERZONA_CURATED_FACTS). Load tag " + TAG),
)

# Estimates. value_t / low / high are tonnes on the stated basis; mineral keys match markets.risk_minerals.
# occurrence None = Man Maw (created by this script).
EST = [
    dict(occ=1423545, site="Rubaya", mineral="tantalum", basis="ELEMENTAL_CONTENT", year=2025, method="reported_share",
         share_low=15, share_high=20, confidence="LOW", product="Coltan (tantalum-niobium ore), artisanal",
         notes="Reported shares of world coltan supply, not measured output: about 20% (library doc 447) and about 15% (doc 455). "
               "Tonnes are those shares of the USGS 2025 world tantalum mine output (2,500 t). Part of this ore is reported to be exported "
               "through Rwanda, so it may also sit inside Rwanda's USGS figure.",
         sources=[{"doc": 447}, {"doc": 455}]),
    dict(occ=BISIE, site="Bisie (Alphamin)", mineral="tin", basis="ELEMENTAL_CONTENT", year=2025, method="company_reported",
         value=18576, confidence="HIGH", product="Tin concentrate (contained tin)",
         notes="Contained tin produced in calendar 2025 (company figure; 2026 guidance about 20,000 t). Production was suspended in March "
               "2025 for security reasons and restarted from mid-April. Doc 447 gives about 6% of world tin.",
         sources=[{"url": "https://www.alphaminresources.com/2026/01/19/alphamin-announces-record-fy2025-tin-production-fy2026-production-guidance-exploration-update-senior-management-changes/"},
                  {"doc": 447}]),
    dict(occ=None, site="Man Maw (Wa State)", mineral="tin", basis="ELEMENTAL_CONTENT", year=2025, method="country_allocation",
         country_t=12000, alloc_low=70, alloc_high=95, confidence="LOW", product="Tin concentrate (contained tin)",
         notes="Myanmar's USGS 2025 tin mine output (12,000 t) allocated to Man Maw at 70% (Reuters column) to 95% (Wa State share, USGS NMIC "
               "via The Irrawaddy). No official production statistics exist; output is inferred from Chinese customs data. The mine was "
               "largely suspended from August 2023 and restarted in 2026.",
         sources=[{"url": "https://mining.com/?p=1136715"}, {"url": "https://www.irrawaddy.com/news/burma/have-the-wa-cornered-the-global-tin-trade.html"},
                  {"url": "https://crisisgroup.org/visual-explainers/critical-minerals-myanmar/tin/"}]),
    dict(occ=1223202, site="Chipwi-Pangwa rare-earth mining area (Kachin)", mineral="rare_earths", basis="COMPOUND_WEIGHT", year=2025,
         method="country_allocation", country_t=22000, alloc_low=50, alloc_high=100, alloc_mid=80, confidence="LOW",
         product="Rare-earth concentrate (REO), mostly ion-adsorption clay, artisanal and small-scale",
         notes="Myanmar's USGS 2025 rare-earth mine output (22,000 t REO) allocated to the Chipwi-Pangwa area: IEA says most Myanmar REE "
               "mining is near the Pangwa border crossing in Kachin (library doc 57); satellite counts put nearly 80% of northern Myanmar's "
               "rare-earth mines in Kachin (Stimson, The Irrawaddy). Range 50-100%, central 80%. Attached to one of four USGS 'Mine in "
               "Chipwi' records (area-centre positions, 1223200/02/06/07). Kachin Independence Army control since late 2024; mining paused.",
         sources=[{"doc": 57}, {"url": "https://www.stimson.org/?p=128040"}, {"url": "https://www.frontiermyanmar.net/en/strategic-bargaining-chips-kachins-rare-earth-mining-pause/"}]),
    dict(occ=1198693, site="Moma (Kenmare)", mineral="titanium", basis="GROSS_WEIGHT", year=2025, method="company_reported",
         value=842300, confidence="HIGH", product="Ilmenite",
         notes="Ilmenite produced in 2025 (company figure, down 17% on 2024's 1,008,900 t). USGS world figure is titanium mineral concentrates.",
         sources=[{"url": "https://www.kenmareresources.com/our-business/the-moma-mine/"}]),
    dict(occ=1198693, site="Moma (Kenmare)", mineral="zirconium", basis="GROSS_WEIGHT", year=2025, method="company_reported",
         value=50000, confidence="MEDIUM", product="Primary zircon",
         notes="Sum of Kenmare's four 2025 quarterly primary zircon figures (14.0 + 13.1 + 12.3 + 10.6 kt); our sum, not a reported annual total.",
         sources=[{"url": "https://www.lse.co.uk/rns/KMR/q3-2025-production-report-h0sh69at9vuyp6s.html"}]),
    dict(occ=1184233, site="Goulamina (Ganfeng)", mineral="lithium", basis="ELEMENTAL_CONTENT", year=2025, method="company_reported",
         gross=336600, li2o_pct=6.0, confidence="MEDIUM", product="Spodumene concentrate",
         notes="336,600 t spodumene concentrate in 2025, the first year (Asian Metal on Ganfeng's annual results). Lithium content assumes "
               "6% Li2O concentrate (not reported). Design capacity 506,000 t/yr concentrate.",
         sources=[{"url": "https://www.asianmetal.com/news/2308333/Ganfeng-Lithium's-annual-LCE-output-jumps-40-YoY/1"}]),
    dict(occ=BOUGOUNI, site="Bougouni (Kodal)", mineral="lithium", basis="ELEMENTAL_CONTENT", year=2025, method="company_reported",
         gross=45000, li2o_pct=5.39, lower_bound=True, confidence="MEDIUM", product="Spodumene concentrate",
         notes="Over 45,000 t of spodumene product at 5.39% Li2O made from first production (February 2025) to early December 2025 "
               "(Kodal update): a lower bound for 2025. Stage 1 target 125,000 t/yr concentrate.",
         sources=[{"url": "https://www.engineeringnews.co.za/article/bougouni-lithium-project-mali-update-2025-12-05"}]),
]

USGS = {"tantalum": "Tantalum", "tin": "Tin", "rare_earths": "Rare Earths", "titanium": "Titanium Mineral Concentrates",
        "zirconium": "Zirconium", "lithium": "Lithium"}
MULT = {"tantalum": 1, "tin": 1, "rare_earths": 1, "titanium": 1000, "zirconium": 1000, "lithium": 1}

DDL = """
CREATE TABLE IF NOT EXISTS core.site_output_estimates (
  estimate_id serial PRIMARY KEY,
  occurrence_id integer NOT NULL REFERENCES core.occurrences(occurrence_id),
  site_label text NOT NULL,
  mineral text NOT NULL,                 -- markets.risk_minerals.mineral
  basis text NOT NULL,                   -- ELEMENTAL_CONTENT / GROSS_WEIGHT / COMPOUND_WEIGHT, as core.facility_capacity
  product_form text,
  year integer NOT NULL,
  value_t numeric,                       -- best single figure (tonnes, on basis)
  value_low_t numeric,
  value_high_t numeric,
  is_lower_bound boolean NOT NULL DEFAULT false,
  world_t numeric,                       -- USGS world mine output for the year (same basis as markets.supply_concentration)
  share_world_pct numeric,
  share_world_low_pct numeric,
  share_world_high_pct numeric,
  method text NOT NULL CHECK (method IN ('company_reported','reported_share','country_allocation')),
  confidence text NOT NULL CHECK (confidence IN ('HIGH','MEDIUM','LOW')),
  notes text,
  sources jsonb,
  source_system text NOT NULL DEFAULT 'INTERZONA_CURATED_FACTS',
  created_by text NOT NULL,
  created_date timestamptz NOT NULL DEFAULT now()
);
COMMENT ON TABLE core.site_output_estimates IS 'Output estimates for producing sites missing from the USGS capacity lists (artisanal and conflict-area sites), with method, range, sources and confidence. Not nameplate capacity.';
"""


def r(x, nd=1):
    return None if x is None else round(x, nd)


def main():
    g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
    c = g.cursor()
    if UNDO:
        c.execute("SELECT to_regclass('core.site_output_estimates')")
        if c.fetchone()[0]:
            c.execute("DROP TABLE core.site_output_estimates")
        for oid, f in FIXES.items():
            o = f["old"]
            c.execute("UPDATE core.occurrences SET status = %s, modified_by = NULL, modified_date = NULL WHERE occurrence_id = %s AND modified_by = %s", (o["status"], oid, TAG))
            if "lon" in o:
                c.execute("UPDATE core.occurrences SET position_accuracy = %s, geom = ST_SetSRID(ST_MakePoint(%s,%s),4326) WHERE occurrence_id = %s", (o["position_accuracy"], o["lon"], o["lat"], oid))
        c.execute("DELETE FROM core.external_ids WHERE created_by = %s", (TAG,))
        c.execute("DELETE FROM core.occurrence_commodities WHERE created_by = %s", (TAG,))
        c.execute("DELETE FROM core.occurrences WHERE created_by = %s", (TAG,))
        g.commit(); print("undone - now run load_ucdp_ged_20261214.py --derive"); return

    c.execute("SELECT count(*) FROM core.occurrences WHERE created_by = %s", (TAG,)); assert c.fetchone()[0] == 0, "already loaded"
    # check the occurrences being fixed still hold the values we expect
    for oid, f in FIXES.items():
        c.execute("SELECT status, position_accuracy, round(ST_X(geom)::numeric,3), round(ST_Y(geom)::numeric,3) FROM core.occurrences WHERE occurrence_id = %s", (oid,))
        st, pa, lon, lat = c.fetchone()
        assert st == f["old"]["status"], (oid, st)
        if "lon" in f["old"]:
            assert pa == f["old"]["position_accuracy"] and float(lon) == f["old"]["lon"] and float(lat) == f["old"]["lat"], (oid, pa, lon, lat)
    c.execute("""SELECT occurrence_id, name FROM core.occurrences WHERE is_active AND name ~* 'man ?maw' AND core.iso3_of(country_name) = 'MMR'""")
    same = c.fetchall(); assert not same, f"Man Maw already present: {same}"

    c.execute(DDL)
    # Man Maw occurrence
    c.execute("SELECT jurisdiction_id FROM core.jurisdictions WHERE level = 'COUNTRY' AND iso_code = 'MM'"); MMR = c.fetchone()[0]
    c.execute("SELECT commodity_id FROM core.commodities WHERE commodity_name = 'Sn'"); SN = c.fetchone()[0]
    m = MAN_MAW
    c.execute("""INSERT INTO core.occurrences (name, is_deposit, jurisdiction_id, geom, status, size_category, mineralization_style, geological_district,
                 comments, position_accuracy, is_active, created_by, created_date) VALUES (%s,true,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326),'PRODUCER','LARGE',%s,%s,%s,'TOWN_CENTROID',true,%s,now())
                 RETURNING occurrence_id""", (m["name"], MMR, m["lon"], m["lat"], m["style"], m["district"], m["comments"], TAG))
    man_maw = c.fetchone()[0]
    c.execute("INSERT INTO core.occurrence_commodities (occurrence_id, commodity_id, commodity_role, is_active, created_by) VALUES (%s,%s,'PRIMARY',true,%s)", (man_maw, SN, TAG))
    c.execute("INSERT INTO core.external_ids (entity_type, entity_id, source_system, source_id, match_confidence, created_by) VALUES ('OCCURRENCE',%s,'INTERZONA_CURATED_FACTS','Man Maw (Crisis Group, Reuters column, The Irrawaddy)','MEDIUM',%s)", (man_maw, TAG))

    # fixes
    for oid, f in FIXES.items():
        n = f["new"]
        c.execute("UPDATE core.occurrences SET status = %s, modified_by = %s, modified_date = now(), comments = coalesce(comments,'') || %s WHERE occurrence_id = %s",
                  (n["status"], TAG, f" [15 Dec 2026: {f['why']}]", oid))
        if "lon" in n:
            c.execute("UPDATE core.occurrences SET position_accuracy = %s, geom = ST_SetSRID(ST_MakePoint(%s,%s),4326) WHERE occurrence_id = %s", (n["position_accuracy"], n["lon"], n["lat"], oid))

    # estimates
    out = []
    for e in EST:
        c.execute("SELECT sum(world_total_reported) FROM markets.supply_concentration WHERE is_active AND stage = 'mine_production' AND commodity = %s AND data_year = 2025", (USGS[e["mineral"]],))
        world = float(c.fetchone()[0]) * MULT[e["mineral"]]
        lo = hi = val = None
        if e["method"] == "reported_share":
            lo, hi = world * e["share_low"] / 100, world * e["share_high"] / 100; val = (lo + hi) / 2
        elif e["method"] == "country_allocation":
            lo, hi = e["country_t"] * e["alloc_low"] / 100, e["country_t"] * e["alloc_high"] / 100
            val = e["country_t"] * e.get("alloc_mid", (e["alloc_low"] + e["alloc_high"]) / 2) / 100
        elif "gross" in e:
            val = e["gross"] * e["li2o_pct"] / 100 * LI_PER_LI2O
        else:
            val = e["value"]
        occ = e["occ"] or man_maw
        row = (occ, e["site"], e["mineral"], e["basis"], e["product"], e["year"], r(val, 0), r(lo, 0), r(hi, 0), bool(e.get("lower_bound")), round(world),
               r(100 * val / world), r(100 * lo / world) if lo is not None else None, r(100 * hi / world) if hi is not None else None,
               e["method"], e["confidence"], e["notes"], json.dumps(e["sources"]), TAG)
        c.execute("""INSERT INTO core.site_output_estimates (occurrence_id, site_label, mineral, basis, product_form, year, value_t, value_low_t, value_high_t,
                     is_lower_bound, world_t, share_world_pct, share_world_low_pct, share_world_high_pct, method, confidence, notes, sources, created_by)
                     VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""", row)
        out.append(row)
    for row in out:
        print(f"{row[1]:<48} {row[2]:<12} {row[6]!s:>9} t  ({row[7]}-{row[8]})  share {row[11]}%  [{row[14]}, {row[15]}]{' lower bound' if row[9] else ''}")
    if DRY:
        g.rollback(); print("DRY RUN - nothing written")
    else:
        g.commit(); print(f"loaded {len(out)} estimates; Man Maw occurrence {man_maw} - now run load_ucdp_ged_20261214.py --derive")


if __name__ == "__main__":
    main()
