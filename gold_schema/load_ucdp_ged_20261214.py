"""Loads the UCDP Georeferenced Event Dataset (GED) Global 26.1 (organised violence 1989-2025) and the UCDP Candidate Events Dataset
2026 (preliminary: quarterly 26.01.26.09 Jan-Sep 2026 + monthly 26.0.10 Oct 2026) into core.ucdp_events, then builds
core.conflict_proximity: per active occurrence (mines, deposits, facilities) and per project, events and best-estimate fatalities
within 50 km and 100 km in the last 3 and 10 years.

Licence: CC BY 4.0 (https://ucdp.uu.se/downloads/, checked 2026-12-14) - "free to use and redistribute them provided you cite the
relevant publications". Evidence: D:/CriticalMineralsDB/Documents/Licence_Evidence/UCDP/EVIDENCE.md.
Files: D:/CriticalMineralsDB/Global/UCDP_GED_20261214 (bulk CSV downloads; the token API was not used).

Location precision (GED codebook where_prec): 1 exact, 2 within 25 km of a known point, 3 second-order admin unit (centroid),
4 first-order admin unit (centroid), 5 linear feature / fuzzy area, 6 country only, 7 international waters/airspace.
Distance counts use: 50 km rings -> where_prec 1-2 only; 100 km rings -> where_prec 1-3. Precision 4-7 never counted
(a province or country centroid says nothing about distance to a site).
Windows are relative to as_of = latest event end date loaded (Candidate data included, flagged; Candidate events are preliminary
and can be revised or dropped in the next annual GED release).
Not loaded: source_article / source_headline / source_original text (news-report wording, not needed).

Usage: python load_ucdp_ged_20261214.py [--dry] | --derive (rebuild core.conflict_proximity only) | --undo
       python load_ucdp_ged_20261214.py --add-candidate <GEDEvent_vYY_0_M.csv> [--dry]
         (monthly refresh: adds one new monthly Candidate file to core.ucdp_events - its rows replace any with the same event id - and
          rebuilds core.conflict_proximity; called by monthly_refresh.py)
"""
import csv, datetime, io, os, re, sys
import psycopg2

TAG = "ucdp_ged_20261214"
DIR = r"D:/CriticalMineralsDB/Global/UCDP_GED_20261214"
EVID = r"D:/CriticalMineralsDB/Documents/Licence_Evidence/UCDP/EVIDENCE.md"
FILES = [  # (dataset label, file, is_candidate, priority: higher wins on duplicate ids)
    ("GED 26.1", "ged261/GEDEvent_v26_1.csv", False, 0),
    ("Candidate 26.01.26.09", "GEDEvent_v26_01_26_09.csv", True, 1),
    ("Candidate 26.0.10", "GEDEvent_v26_0_10.csv", True, 2),
]
HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {}
for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
    if "=" in l and not l.startswith("#"):
        k, v = l.strip().split("=", 1); ENV[k] = v.strip().strip('"')

MANUAL_ISO3 = {"Ivory Coast": "CIV", "Bosnia-Herzegovina": "BIH", "Kingdom of eSwatini (Swaziland)": "SWZ"}
TYPE = {"1": "state-based", "2": "non-state", "3": "one-sided"}

CREDIT_GED = ("UCDP Georeferenced Event Dataset (GED) Global version 26.1, Uppsala Conflict Data Program (ucdp.uu.se), CC BY 4.0. "
              "Davies, S., Pettersson, T. and Oberg, M. (2026) Organized violence 1989-2025, and violent political protests, Journal of Peace "
              "Research, doi:10.1093/jopres/xjag046; Sundberg, R. and Melander, E. (2013) Introducing the UCDP Georeferenced Event Dataset, "
              "Journal of Peace Research 50(4).")
CREDIT_CAND = ("UCDP Candidate Events Dataset versions 26.01.26.09 and 26.0.10 (preliminary), Uppsala Conflict Data Program (ucdp.uu.se), "
               "CC BY 4.0. Hegre, H., Croicu, M., Eck, K. and Hogbladh, S. (2020) Introducing the UCDP Candidate Events Dataset, Research & Politics.")


def connect():
    return psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm",
                            user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])


def undo():
    g = connect(); c = g.cursor()
    c.execute("""DROP VIEW IF EXISTS core.project_conflict; DROP VIEW IF EXISTS core.occurrence_conflict;
                 DROP TABLE IF EXISTS core.conflict_proximity; DROP TABLE IF EXISTS core.ucdp_events;
                 DELETE FROM core.data_sources WHERE source_system IN ('UCDP_GED_261', 'UCDP_CANDIDATE_2026');""")
    g.commit(); print("UNDONE", TAG)


def read_events():
    best = {}
    for label, f, cand, pri in FILES:
        n = 0
        for r in csv.DictReader(open(os.path.join(DIR, f), encoding="utf-8")):
            n += 1
            key = int(r["id"])
            if key in best and best[key][0] > pri:
                continue
            best[key] = (pri, label, cand, r)
        print(f"  {label}: {n:,} rows")
    return best


def build_proximity(c):
    c.execute("SELECT max(date_end) FROM core.ucdp_events"); as_of = c.fetchone()[0]
    print("as_of", as_of)
    c.execute("""
    DROP VIEW IF EXISTS core.project_conflict; DROP VIEW IF EXISTS core.occurrence_conflict;
    DROP TABLE IF EXISTS core.conflict_proximity;
    -- events pre-aggregated to distinct points (many events share a town point), last 10 years, precision 1-3 only
    CREATE TEMP TABLE cp_pts ON COMMIT DROP AS
    SELECT ST_SetSRID(ST_MakePoint(lon, lat), 4326)::geography geog, where_prec,
           count(*) FILTER (WHERE y3) n3, coalesce(sum(best) FILTER (WHERE y3),0) d3,
           count(*) n10, sum(best) d10,
           coalesce(sum(best) FILTER (WHERE type_of_violence=1),0) d10_sb,
           coalesce(sum(best) FILTER (WHERE type_of_violence=2),0) d10_ns,
           coalesce(sum(best) FILTER (WHERE type_of_violence=3),0) d10_os,
           count(*) FILTER (WHERE y3 AND is_candidate) n3_cand,
           max(date_start) last_date
    FROM (SELECT e.*, e.date_start > %(a)s::date - interval '3 years' AS y3 FROM core.ucdp_events e
          WHERE e.where_prec <= 3 AND e.date_start > %(a)s::date - interval '10 years') e
    GROUP BY lon, lat, where_prec;
    CREATE INDEX ON cp_pts USING gist (geog);
    ANALYZE cp_pts;

    CREATE TEMP TABLE cp_sites ON COMMIT DROP AS
    SELECT 'occurrence'::text site_type, o.occurrence_id site_id, o.occurrence_id, o.name, o.country_name country,
           o.position_accuracy location_precision, o.geog
    FROM core.occurrences o WHERE o.is_active AND o.geog IS NOT NULL
    UNION ALL
    SELECT 'project', p.project_id, p.occurrence_id, p.name, o.country_name,
           CASE WHEN p.geom IS NOT NULL THEN coalesce(p.location_precision, 'project point') ELSE coalesce(o.position_accuracy, 'occurrence point') END,
           coalesce(p.geom::geography, o.geog)
    FROM core.projects p LEFT JOIN core.occurrences o ON o.occurrence_id = p.occurrence_id AND o.is_active
    WHERE p.is_active AND coalesce(p.geom::geography, o.geog) IS NOT NULL;

    CREATE TABLE core.conflict_proximity AS
    SELECT s.site_type, s.site_id, s.occurrence_id, s.name, s.country, s.location_precision,
           %(a)s::date AS as_of,
           coalesce(sum(p.n3)  FILTER (WHERE p.where_prec <= 2 AND p.dist <= 50000),0)::int  events_50km_3y,
           coalesce(sum(p.d3)  FILTER (WHERE p.where_prec <= 2 AND p.dist <= 50000),0)::int  deaths_50km_3y,
           coalesce(sum(p.n10) FILTER (WHERE p.where_prec <= 2 AND p.dist <= 50000),0)::int  events_50km_10y,
           coalesce(sum(p.d10) FILTER (WHERE p.where_prec <= 2 AND p.dist <= 50000),0)::int  deaths_50km_10y,
           coalesce(sum(p.n3),0)::int  events_100km_3y,
           coalesce(sum(p.d3),0)::int  deaths_100km_3y,
           coalesce(sum(p.n10),0)::int events_100km_10y,
           coalesce(sum(p.d10),0)::int deaths_100km_10y,
           coalesce(sum(p.d10_sb),0)::int deaths_100km_10y_state_based,
           coalesce(sum(p.d10_ns),0)::int deaths_100km_10y_non_state,
           coalesce(sum(p.d10_os),0)::int deaths_100km_10y_one_sided,
           coalesce(sum(p.n3_cand),0)::int candidate_events_100km_3y,
           round((min(p.dist) FILTER (WHERE p.where_prec <= 2) / 1000.0)::numeric, 1) nearest_event_km_10y,
           max(p.last_date) last_event_date_100km
    FROM cp_sites s
    LEFT JOIN LATERAL (SELECT t.*, ST_Distance(s.geog, t.geog) dist FROM cp_pts t WHERE ST_DWithin(s.geog, t.geog, 100000)) p ON true
    GROUP BY s.site_type, s.site_id, s.occurrence_id, s.name, s.country, s.location_precision;
    ALTER TABLE core.conflict_proximity ADD PRIMARY KEY (site_type, site_id);
    CREATE INDEX ON core.conflict_proximity (occurrence_id);
    """, {"a": as_of})
    c.execute("""
    COMMENT ON TABLE core.conflict_proximity IS %s;
    CREATE VIEW core.occurrence_conflict AS SELECT * FROM core.conflict_proximity WHERE site_type = 'occurrence';
    CREATE VIEW core.project_conflict AS SELECT * FROM core.conflict_proximity WHERE site_type = 'project';
    GRANT SELECT ON core.conflict_proximity, core.occurrence_conflict, core.project_conflict TO cm_app_readonly;
    """, (f"Organised violence near sites, from core.ucdp_events (UCDP GED 26.1 + preliminary Candidate 2026; CC BY 4.0, credit UCDP). "
          f"Windows: last 3 / 10 years to as_of ({as_of}). 50 km counts use only events located exactly or within 25 km (where_prec 1-2); "
          f"100 km counts add second-order admin centroids (where_prec 3); province/country-level events never counted. Deaths = UCDP best "
          f"estimate. nearest_event_km_10y = nearest precision 1-2 event within 100 km in 10 years (NULL = none). site_type occurrence = "
          f"core.occurrences (deposits, mines, facilities); project = core.projects (own point, else its occurrence). Built by {TAG}.",))
    c.execute("SELECT site_type, count(*), count(*) FILTER (WHERE events_100km_10y > 0), count(*) FILTER (WHERE events_50km_3y > 0) FROM core.conflict_proximity GROUP BY 1")
    print("proximity (rows, any 100km/10y, any 50km/3y):", c.fetchall())


def iso3_map(c, countries):
    iso = {}
    for name in countries:
        if name in MANUAL_ISO3:
            iso[name] = MANUAL_ISO3[name]; continue
        c.execute("SELECT coalesce(core.iso3_of(%s), core.iso3_of(trim(regexp_replace(%s, '\\s*\\(.*\\)', ''))))", (name, name))
        iso[name] = (c.fetchone()[0] or "").strip() or None
    missing = [n for n, v in iso.items() if not v]
    assert not missing, missing
    return iso


def add_candidate(path):
    """Adds one monthly UCDP Candidate file (GEDEvent_vYY_0_M.csv): its events replace rows with the same event id, then proximity is rebuilt."""
    m = re.search(r"GEDEvent_v(\d\d)_0_(\d{1,2})\.csv$", os.path.basename(path), re.I)
    assert m, f"not a monthly Candidate file name: {path}"
    label = f"Candidate {m[1]}.0.{int(m[2])}"
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    need = {"id", "relid", "year", "type_of_violence", "where_prec", "latitude", "longitude", "country", "date_start", "date_end", "best"}
    assert rows and need <= set(rows[0]), f"unexpected columns in {path}"
    g = connect(); c = g.cursor()
    c.execute("SELECT count(*) FROM core.ucdp_events WHERE dataset = %s", (label,))
    if c.fetchone()[0]:
        print(f"{label} already loaded - nothing to do"); return
    iso = iso3_map(c, sorted({r["country"] for r in rows}))
    nul = lambda x: None if x in ("", None) else x
    vals = [(int(r["id"]), label, True, r["relid"], r["year"], r["type_of_violence"], TYPE[r["type_of_violence"]], nul(r["conflict_new_id"]),
             r["conflict_name"], r["dyad_name"], r["side_a"], r["side_b"], r["code_status"], r["where_prec"], nul(r["where_coordinates"]),
             nul(r["adm_1"]), nul(r["adm_2"]), float(r["latitude"]), float(r["longitude"]), r["country"], iso[r["country"]], r["country_id"],
             r["region"], nul(r["event_clarity"]), nul(r["date_prec"]), r["date_start"][:10], r["date_end"][:10],
             nul(r["deaths_a"]), nul(r["deaths_b"]), nul(r["deaths_civilians"]), nul(r["deaths_unknown"]), r["best"], nul(r["high"]), nul(r["low"])) for r in rows]
    c.execute("SELECT count(*) FROM core.ucdp_events WHERE event_id = ANY(%s)", ([v[0] for v in vals],)); replaced = c.fetchone()[0]
    c.execute("DELETE FROM core.ucdp_events WHERE event_id = ANY(%s)", ([v[0] for v in vals],))
    from psycopg2.extras import execute_values
    for i in range(0, len(vals), 1000):
        execute_values(c, """INSERT INTO core.ucdp_events (event_id, dataset, is_candidate, relid, year, type_of_violence, violence_type, conflict_new_id,
            conflict_name, dyad_name, side_a, side_b, code_status, where_prec, where_coordinates, adm_1, adm_2, lat, lon, country, iso3, gw_country_id,
            region, event_clarity, date_prec, date_start, date_end, deaths_a, deaths_b, deaths_civilians, deaths_unknown, best, high, low) VALUES %s""",
            vals[i:i + 1000])
    c.execute("UPDATE core.ucdp_events SET geog = ST_SetSRID(ST_MakePoint(lon, lat), 4326)::geography WHERE dataset = %s AND geog IS NULL", (label,))
    print(f"{label}: {len(vals):,} events ({replaced:,} replaced earlier rows with the same id)")
    if "--dry" in sys.argv:
        g.rollback(); print("DRY RUN - rolled back"); return
    build_proximity(c)
    c.execute("SELECT string_agg(DISTINCT replace(dataset, 'Candidate ', ''), ', ' ORDER BY replace(dataset, 'Candidate ', '')) FROM core.ucdp_events WHERE is_candidate")
    rel = c.fetchone()[0]
    c.execute("""UPDATE core.data_sources SET dataset_name = %s, evidence_date = current_date WHERE source_system = 'UCDP_CANDIDATE_2026'""",
              (f"UCDP Candidate Events Dataset (preliminary monthly/quarterly releases {rel})",))
    g.commit(); print("COMMITTED add-candidate", label)


def main():
    if "--undo" in sys.argv:
        return undo()
    if "--derive" in sys.argv:
        g = connect(); c = g.cursor(); build_proximity(c); g.commit(); print("COMMITTED derive", TAG); return
    if "--add-candidate" in sys.argv:
        return add_candidate(sys.argv[sys.argv.index("--add-candidate") + 1])

    best = read_events()
    countries = sorted({v[3]["country"] for v in best.values()})
    print(f"events after de-dup: {len(best):,} | countries: {len(countries)}")
    g = connect(); c = g.cursor()
    iso = {}
    for name in countries:
        if name in MANUAL_ISO3:
            iso[name] = MANUAL_ISO3[name]; continue
        c.execute("SELECT coalesce(core.iso3_of(%s), core.iso3_of(trim(regexp_replace(%s, '\\s*\\(.*\\)', ''))))", (name, name))
        iso[name] = (c.fetchone()[0] or "").strip() or None
    missing = [n for n, v in iso.items() if not v]
    assert not missing, missing

    buf = io.StringIO(); w = csv.writer(buf, lineterminator="\n")
    nul = lambda x: None if x in ("", None) else x  # unquoted empty = NULL in COPY csv
    for key, (pri, label, cand, r) in best.items():
        w.writerow([key, label, cand, r["relid"], r["year"], r["type_of_violence"], TYPE[r["type_of_violence"]], nul(r["conflict_new_id"]),
                    r["conflict_name"], r["dyad_name"], r["side_a"], r["side_b"], r["code_status"], r["where_prec"], nul(r["where_coordinates"]),
                    nul(r["adm_1"]), nul(r["adm_2"]), r["latitude"], r["longitude"], r["country"], iso[r["country"]], r["country_id"],
                    r["region"], nul(r["event_clarity"]), nul(r["date_prec"]), r["date_start"][:10], r["date_end"][:10],
                    nul(r["deaths_a"]), nul(r["deaths_b"]), nul(r["deaths_civilians"]), nul(r["deaths_unknown"]), r["best"], r["high"], r["low"]])
    if "--dry" in sys.argv:
        print("dry run: iso3 map sample", list(iso.items())[:8]); return

    c.execute("""
    DROP VIEW IF EXISTS core.project_conflict; DROP VIEW IF EXISTS core.occurrence_conflict;
    DROP TABLE IF EXISTS core.conflict_proximity; DROP TABLE IF EXISTS core.ucdp_events;
    CREATE TABLE core.ucdp_events (event_id bigint PRIMARY KEY, dataset text NOT NULL, is_candidate boolean NOT NULL, relid text, year smallint,
      type_of_violence smallint NOT NULL, violence_type text NOT NULL, conflict_new_id integer, conflict_name text, dyad_name text,
      side_a text, side_b text, code_status text, where_prec smallint NOT NULL, where_coordinates text, adm_1 text, adm_2 text,
      lat double precision NOT NULL, lon double precision NOT NULL, country text NOT NULL, iso3 char(3), gw_country_id text, region text,
      event_clarity smallint, date_prec smallint, date_start date NOT NULL, date_end date NOT NULL,
      deaths_a integer, deaths_b integer, deaths_civilians integer, deaths_unknown integer, best integer NOT NULL, high integer, low integer);
    """)
    buf.seek(0)
    c.copy_expert("COPY core.ucdp_events (event_id, dataset, is_candidate, relid, year, type_of_violence, violence_type, conflict_new_id, conflict_name, "
                  "dyad_name, side_a, side_b, code_status, where_prec, where_coordinates, adm_1, adm_2, lat, lon, country, iso3, gw_country_id, region, "
                  "event_clarity, date_prec, date_start, date_end, deaths_a, deaths_b, deaths_civilians, deaths_unknown, best, high, low) FROM STDIN WITH (FORMAT csv)", buf)
    c.execute("""
    ALTER TABLE core.ucdp_events ADD COLUMN geog geography(Point, 4326);
    UPDATE core.ucdp_events SET geog = ST_SetSRID(ST_MakePoint(lon, lat), 4326)::geography;
    CREATE INDEX ON core.ucdp_events USING gist (geog);
    CREATE INDEX ON core.ucdp_events (iso3, date_start);
    CREATE INDEX ON core.ucdp_events (date_start);
    ANALYZE core.ucdp_events;
    COMMENT ON TABLE core.ucdp_events IS %s;
    GRANT SELECT ON core.ucdp_events TO cm_app_readonly;
    """, ("UCDP organised-violence events (one row per event): GED Global 26.1 (1989-2025, final) + UCDP Candidate Events 2026 (is_candidate, "
          "preliminary, code_status 'Check ...' = UCDP still verifying). CC BY 4.0 - credit UCDP and cite Davies et al. 2026 / Sundberg & Melander 2013 "
          "(GED), Hegre et al. 2020 (Candidate). violence_type: state-based / non-state / one-sided (against civilians). best = UCDP best fatality "
          "estimate (low/high bounds). where_prec 1 exact, 2 <=25 km, 3 ADM2 centroid, 4 ADM1 centroid, 5 linear/fuzzy, 6 country, 7 intl waters. "
          "country = where the event happened (GED label, e.g. 'DR Congo (Zaire)'); iso3 mapped by loader. Source text not loaded. " + TAG,))
    build_proximity(c)
    today = datetime.date(2026, 12, 14)
    for src, ds, cred, cav in [
        ("UCDP_GED_261", "UCDP Georeferenced Event Dataset (GED) Global version 26.1 - organised violence events 1989-2025 (state-based, non-state, one-sided), georeferenced, with fatality estimates",
         CREDIT_GED, "Events with at least one death in organised violence; best/low/high fatality estimates. Location precision varies (where_prec); "
                     "distance-based counts exclude province/country-level events. Protest events (VPP) not loaded. Not a forecast of future violence."),
        ("UCDP_CANDIDATE_2026", "UCDP Candidate Events Dataset 2026 (preliminary monthly/quarterly releases 26.01.26.09 Jan-Sep 2026 and 26.0.10 Oct 2026)",
         CREDIT_CAND, "Preliminary: events may be revised, recoded or dropped in the next annual GED release; code_status 'Check ...' rows still under review. "
                      "Monthly file supersedes quarterly on duplicate event ids.")]:
        c.execute("""INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required, attribution_text,
                     is_loaded, licence_status, caveats, evidence_location, evidence_date, is_active, created_by)
                     VALUES (%s,%s,%s,%s,%s,true,%s,true,%s,%s,%s,%s,true,%s)
                     ON CONFLICT (source_system) DO UPDATE SET dataset_name = EXCLUDED.dataset_name, licence = EXCLUDED.licence, attribution_text = EXCLUDED.attribution_text,
                     is_loaded = true, licence_status = EXCLUDED.licence_status, caveats = EXCLUDED.caveats, evidence_location = EXCLUDED.evidence_location,
                     evidence_date = EXCLUDED.evidence_date""",
                  (src, "Uppsala Conflict Data Program (UCDP), Department of Peace and Conflict Research, Uppsala University", ds, "CC BY 4.0",
                   "https://ucdp.uu.se/downloads/", cred,
                   "Cleared: UCDP download centre states all datasets are licensed under CC BY 4.0, free to use and redistribute with citation (checked 2026-12-14). Loaded 2026-12-14.",
                   cav, EVID, today, TAG))
    g.commit()
    c.execute("SELECT dataset, count(*), min(date_start), max(date_end), sum(best) FROM core.ucdp_events GROUP BY 1 ORDER BY 1"); [print(" ", x) for x in c.fetchall()]
    print("COMMITTED", TAG)


if __name__ == "__main__":
    main()
