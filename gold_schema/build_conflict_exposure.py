"""Phase 2 of the UCDP work: for each mineral's mine stage, the share of listed site supply that lies near recorded organised violence.

Writes markets.mineral_conflict_exposure (one row per mineral) and markets.mineral_conflict_exposure_sites (the sites behind it).
Site supply = USGS facility nameplate capacity (core.facility_capacity, mine/concentrator/brine rows, data year 2018+, active or
assumed active, one row per occurrence, basis matched to the USGS world figure) plus core.site_output_estimates for producing sites
missing from the capacity lists. Conflict = core.conflict_proximity (UCDP, 50 km, 3 years). World = USGS MCS 2025 mine production.

Shares are of LISTED site supply (capacity and estimates), not of world production: capacity is not output and lists are incomplete.
Three thresholds are kept (any event, >=10 deaths, >=100 deaths within 50 km); positions too vague to judge are a separate bucket.
A mineral is 'measurable' only when listed supply is at least 40% of world output and no more than 50% of it is vaguely placed.

Usage: python build_conflict_exposure.py [--dry]    (rerun after any change to conflict_proximity, capacities or estimates;
monthly_refresh.py runs it after loading new UCDP Candidate files). Background: D:/CriticalMineralsDB/Documents/Risk_Analysis/Phase2_site_coverage_20261215.md
"""
import sys, json, psycopg2

DRY = "--dry" in sys.argv
TAG = "build_conflict_exposure"
ENV = {}
for line in open(r"C:\Users\dean\claude_lithosurfer\lithosurfer-work\.env", encoding="utf-8"):
    if "=" in line and not line.startswith("#"):
        k, v = line.strip().split("=", 1); ENV[k] = v.strip().strip('"')

WORLD_YEAR = 2025
MIN_COVERAGE, MAX_COVERAGE, MAX_VAGUE = 40.0, 200.0, 50.0  # above 200% the capacity lists mix ore and concentrate tonnages
# mineral: (facility_capacity commodity regex, bases, USGS commodity, world unit -> tonnes, basis label)
M = {
    "antimony": ("^Antimony$", ["ELEMENTAL_CONTENT"], "Antimony", 1, "metal content"),
    "barite": ("^Barite$", ["GROSS_WEIGHT"], "Barite", 1000, "gross weight"),
    "aluminium": ("^Bauxite$", ["GROSS_WEIGHT"], "Bauxite", 1000, "bauxite, gross weight"),
    "chromium": ("^Chromium$", ["GROSS_WEIGHT"], "Chromium", 1000, "chromite, gross weight"),
    "cobalt": ("^Cobalt$", ["ELEMENTAL_CONTENT"], "Cobalt", 1, "metal content"),
    "copper": ("^Copper$", ["ELEMENTAL_CONTENT"], "Copper", 1000, "metal content"),
    "fluorspar": ("^Fluorspar$", ["GROSS_WEIGHT"], "Fluorspar", 1000, "gross weight"),
    "graphite": ("^Graphite$", ["GROSS_WEIGHT"], "Graphite (Natural)", 1, "gross weight"),
    "lead": ("^Lead$", ["ELEMENTAL_CONTENT"], "Lead", 1000, "metal content"),
    "lithium": ("^Lithium$", ["ELEMENTAL_CONTENT"], "Lithium", 1, "lithium content"),
    "manganese": ("^Manganese$", ["ELEMENTAL_CONTENT"], "Manganese", 1000, "metal content"),
    "nickel": ("^Nickel$", ["ELEMENTAL_CONTENT"], "Nickel", 1, "metal content"),
    "niobium": ("^Niobium$", ["ELEMENTAL_CONTENT"], "Niobium (Columbium)", 1, "metal content"),
    "palladium": ("^Palladium$", ["ELEMENTAL_CONTENT"], "Palladium", 0.001, "metal content"),
    "platinum": ("^Platinum$", ["ELEMENTAL_CONTENT"], "Platinum", 0.001, "metal content"),
    "phosphate": ("^Phosphate rock$", ["GROSS_WEIGHT"], "Phosphate Rock", 1000, "gross weight"),
    "potash": ("^Potash$", ["COMPOUND_WEIGHT"], "Potash", 1000, "K2O equivalent"),
    "rare_earths": ("^Rare earths$", ["COMPOUND_WEIGHT"], "Rare Earths", 1, "rare-earth oxide"),
    "silver": ("^Silver$", ["ELEMENTAL_CONTENT"], "Silver", 1, "metal content"),
    "tantalum": ("^Tantalum$", ["ELEMENTAL_CONTENT"], "Tantalum", 1, "metal content"),
    "tin": ("^Tin$", ["ELEMENTAL_CONTENT"], "Tin", 1, "metal content"),
    "titanium": ("^Titanium$", ["GROSS_WEIGHT"], "Titanium Mineral Concentrates", 1000, "concentrate, gross weight"),
    "tungsten": ("^Tungsten$", ["ELEMENTAL_CONTENT"], "Tungsten", 1, "metal content"),
    "vanadium": ("^Vanadium$", ["ELEMENTAL_CONTENT"], "Vanadium", 1, "metal content"),
    "zinc": ("^Zinc$", ["ELEMENTAL_CONTENT"], "Zinc", 1000, "metal content"),
    "zirconium": ("^Zirconium$", ["GROSS_WEIGHT"], "Zirconium", 1000, "zircon, gross weight"),
}
INACTIVE = r"^(inactive|c&m|cm|c|care.*|suspended|s|closed|in development|development|uc|u)$"
# Vague = no usable position: REGIONAL/UNRELIABLE, or a USGS line for a whole province/state/region ("Mines in Nord-Kivu Province").
# District, township, town and deposit lines ("Mines in Rutsiro District", "Mine in Rocanville deposit") count as placed.
VAGUE_SQL = ("(coalesce(cp.location_precision,'') IN ('REGIONAL','UNRELIABLE') OR cp.site_id IS NULL"
             " OR o.name ~* '^(mines?|plants?|refiner(y|ies)|smelters?) in .*\\m(province|region|regional state|state|oblast|governorate|department|county)\\M')")
# Known source errors left out of the sums (not fixed in the source table).
EXCLUDE = "NOT (fc.commodity_name = 'Silver' AND fc.annual_capacity >= 1e6)"  # Red Dog silver line: 6,500,000 t (USGS US facilities 2026)

DDL = """
CREATE TABLE IF NOT EXISTS markets.mineral_conflict_exposure (
  mineral text PRIMARY KEY, label text, stage text NOT NULL DEFAULT 'mine_production', basis text, world_year int, world_t numeric,
  conflict_as_of date, n_sites int, listed_t numeric, coverage_pct numeric, vague_pct numeric, measurable boolean, not_measurable_reason text,
  any_event_pct numeric, deaths10_pct numeric, deaths100_pct numeric,       -- shares of LISTED supply (placed sites) within 50 km, 3 years
  any_event_t numeric, deaths10_t numeric, deaths100_t numeric,
  estimates_t numeric,                                                       -- part of listed supply from core.site_output_estimates
  unplaced_countries jsonb,                                                  -- producers (>=2% of world) whose output is mostly not tied to sites
  built_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS markets.mineral_conflict_exposure_sites (
  mineral text NOT NULL, occurrence_id int NOT NULL, name text, country text, source text, listed_t numeric, share_of_listed_pct numeric,
  location_precision text, events_50km_3y int, deaths_50km_3y int, events_100km_3y int, deaths_100km_3y int, vague boolean,
  PRIMARY KEY (mineral, occurrence_id));
GRANT SELECT ON markets.mineral_conflict_exposure, markets.mineral_conflict_exposure_sites TO cm_app_readonly;
COMMENT ON TABLE markets.mineral_conflict_exposure IS 'Share of listed mine-stage site supply (USGS nameplate capacity + core.site_output_estimates) within 50 km of UCDP organised violence over 3 years; built by gold_schema/build_conflict_exposure.py. Shares of listed supply, not of world output; recorded past violence, not a forecast.';
"""


def main():
    g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
    c = g.cursor()
    c.execute(DDL)
    c.execute("SELECT max(as_of) FROM core.conflict_proximity"); as_of = c.fetchone()[0]
    c.execute("SELECT mineral, label FROM markets.risk_minerals"); labels = dict(c.fetchall())
    c.execute("DELETE FROM markets.mineral_conflict_exposure_sites"); c.execute("DELETE FROM markets.mineral_conflict_exposure")
    summary = []
    for mineral, (rx, bases, usgs, mult, basis) in M.items():
        # USGS can hold two tables for one commodity (titanium: ilmenite and rutile); use the largest one for world and country figures
        c.execute("""SELECT group_id, world_total_reported FROM markets.supply_concentration WHERE is_active AND stage = 'mine_production' AND commodity = %s AND data_year = %s
                     ORDER BY world_total_reported DESC NULLS LAST LIMIT 1""", (usgs, WORLD_YEAR))
        gid, wt = c.fetchone()
        world = float(wt or 0) * mult
        c.execute(f"""
          WITH cap AS (
            SELECT DISTINCT ON (fc.occurrence_id) fc.occurrence_id, fc.annual_capacity::numeric AS t, 'USGS facility capacity ' || fc.data_year AS src
            FROM core.facility_capacity fc
            WHERE fc.is_active AND fc.facility_stage IN ('Mine','Concentrator','Brine operation') AND fc.annual_capacity > 0 AND fc.data_year >= 2018
              AND fc.commodity_name ~* %(rx)s AND fc.capacity_basis = ANY(%(bases)s) AND coalesce(fc.facility_status,'') !~* %(inactive)s
              AND fc.occurrence_id IS NOT NULL AND {EXCLUDE}
            ORDER BY fc.occurrence_id, fc.data_year DESC, fc.annual_capacity DESC),
          est AS (
            SELECT e.occurrence_id, e.value_t AS t, 'Interzona output estimate ' || e.year || ' (' || e.method || ', ' || lower(e.confidence) || ' confidence)' AS src
            FROM core.site_output_estimates e WHERE e.mineral = %(mineral)s AND e.occurrence_id NOT IN (SELECT occurrence_id FROM cap)),
          s AS (SELECT * FROM cap UNION ALL SELECT * FROM est)
          SELECT s.occurrence_id, o.name, o.country_name, s.src, s.t, cp.location_precision, cp.events_50km_3y, cp.deaths_50km_3y, cp.events_100km_3y, cp.deaths_100km_3y,
                 {VAGUE_SQL} AS vague, core.iso3_of(o.country_name) AS iso3
          FROM s JOIN core.occurrences o ON o.occurrence_id = s.occurrence_id
          LEFT JOIN core.conflict_proximity cp ON cp.site_type = 'occurrence' AND cp.site_id = s.occurrence_id""",
          dict(rx=rx, bases=bases, inactive=INACTIVE, mineral=mineral))
        sites = c.fetchall()
        listed = sum(float(s[4]) for s in sites)
        est_t = sum(float(s[4]) for s in sites if s[3].startswith("Interzona"))
        vague_t = sum(float(s[4]) for s in sites if s[10])
        placed = [s for s in sites if not s[10]]
        tot = lambda f: sum(float(s[4]) for s in placed if f(s))
        any_t, d10_t, d100_t = tot(lambda s: (s[6] or 0) > 0), tot(lambda s: (s[7] or 0) >= 10), tot(lambda s: (s[7] or 0) >= 100)
        pct = lambda x: round(100 * x / listed, 1) if listed else None
        coverage = round(100 * listed / world, 1) if world else None
        vague_pct = pct(vague_t)
        reason = None
        if not listed: reason = "no listed site supply"
        elif coverage < MIN_COVERAGE: reason = f"listed sites cover only {coverage}% of world output"
        elif coverage > MAX_COVERAGE: reason = f"listed site figures add up to {coverage}% of world output (ore and concentrate tonnages are mixed)"
        elif vague_pct > MAX_VAGUE: reason = f"{vague_pct}% of listed supply has only a province-level or vaguer position"
        # producers whose output is mostly not tied to sites
        c.execute("""SELECT core.iso3_of(scc.country), scc.country, scc.value_num, scc.share_pct FROM markets.supply_concentration_countries scc
                     WHERE scc.group_id = %s AND scc.share_pct >= 2 AND scc.country !~* '^(other|world|total)'""", (gid,))
        unplaced = []
        for iso, cname, val, share in c.fetchall():
            prod = float(val) * mult
            here = sum(float(s[4]) for s in placed if s[11] == iso)
            if prod > 0 and here < 0.5 * prod:
                unplaced.append({"country": cname, "share_of_world_pct": round(float(share), 1), "placed_site_supply_pct_of_country": round(100 * here / prod)})
        unplaced.sort(key=lambda u: -u["share_of_world_pct"])
        c.execute("""INSERT INTO markets.mineral_conflict_exposure (mineral, label, basis, world_year, world_t, conflict_as_of, n_sites, listed_t, coverage_pct, vague_pct,
                     measurable, not_measurable_reason, any_event_pct, deaths10_pct, deaths100_pct, any_event_t, deaths10_t, deaths100_t, estimates_t, unplaced_countries)
                     VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                  (mineral, labels.get(mineral, mineral), basis, WORLD_YEAR, round(world), as_of, len(sites), round(listed), coverage, vague_pct, reason is None, reason,
                   *((pct(any_t), pct(d10_t), pct(d100_t), round(any_t), round(d10_t), round(d100_t)) if reason is None else (None,) * 6),  # no shares when not measurable
                   round(est_t), json.dumps(unplaced)))
        for s in sites:
            c.execute("""INSERT INTO markets.mineral_conflict_exposure_sites VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                      (mineral, s[0], s[1], s[2], s[3], round(float(s[4])), pct(float(s[4])), s[5], s[6], s[7], s[8], s[9], s[10]))
        summary.append((mineral, len(sites), coverage, vague_pct, reason is None, pct(any_t), pct(d10_t), pct(d100_t), len(unplaced)))
    print("mineral\tsites\tcoverage%\tvague%\tmeasurable\tany_event%\tdeaths10%\tdeaths100%\tunplaced_producers")
    for r in summary: print("\t".join(map(str, r)))
    if DRY: g.rollback(); print("DRY RUN - nothing written")
    else: g.commit(); print(f"built markets.mineral_conflict_exposure ({len(summary)} minerals), conflict as of {as_of}")


if __name__ == "__main__":
    main()
