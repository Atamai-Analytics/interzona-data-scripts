"""Record the USGS NGDB 1962-2023 consolidated release (doi 10.5066/P1FXE9GK, CC0) on the USA_USGS_NGDB core.data_sources row (8 Dec 2026 load)."""
import os, psycopg2
HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {}
for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
    l = l.strip()
    if l and not l.startswith("#") and "=" in l:
        k, v = l.split("=", 1); ENV[k.strip()] = v.strip().strip('"').strip("'")
g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
c = g.cursor()
add = (" 2026-12-08: added 246,049 samples (11.95M results) not yet loaded from 'Geochemical data for rock, sediment, soil, and mineral samples, "
       "United States and territories, 1962 to 2023', USGS data release doi:10.5066/P1FXE9GK (2026), marked CC0 1.0 (evidence in the same folder); "
       "total now 1,212,005 samples.")
c.execute("""UPDATE core.data_sources SET licence_status = licence_status || %s,
               dataset_name = 'National Geochemical Database (NGDB): rock, sediment, soil, concentrate and mineral geochemistry (incl. 1962-2023 release doi 10.5066/P1FXE9GK)'
             WHERE source_system = 'USA_USGS_NGDB' AND licence_status NOT LIKE '%%P1FXE9GK%%'""", (add,))
print("updated", c.rowcount); g.commit(); g.close()
