"""Load Chile's mining-concession fee register (company holders only) and the names of the largest holders (2026-11-29).

Source: Tesorería General de la República, "Nómina de patentes de minas" (datos.gob.cl dataset 1f5c29dd-e67a-4383-9fbd-4014f418d9a5,
licence Creative Commons CCZero), file tb_patentes_mineras_october_2026_data.csv (744,616 rows; fee periods 2021-2026), downloaded
29 Nov 2026 on user OK into D:/CriticalMineralsDB/Chile/Tesoreria_patentes_mineras. Rows of natural persons are already redacted
by the Tesorería (PROTEGIDO/SUPRIMIDO) and are NOT loaded; only TIPO_PERSONA = 'JURIDICA' (companies) rows are loaded.
No geometry and no commodity: one row per concession fee per period (ROL, concession name, location text, commune, region).
FORMULARIO 40 = exploitation concession fee (pertenencias), 41 = exploration concession fee (ChileAtiende/Sernageomin fichas 26509, 55995).

Holder names: the register has only the RUT. chile_concession_holders_20261129.json names the 25 largest holders (2026 period),
checked against SII/CMF mirrors, SMA/SEA filings and the Diario Oficial (source_url + confidence per row); company_id links the group
company in core.companies where it exists.

Tables: core.chile_mining_concessions, core.chile_concession_holders.
Rollback: python chile_concessions_20261129.py --undo
Usage: python chile_concessions_20261129.py [--dry | --undo]
"""
import io, json, os, sys
import pandas as pd
import psycopg2

DRY = "--dry" in sys.argv
UNDO = "--undo" in sys.argv
HERE = os.path.dirname(os.path.abspath(__file__))
TAG = "chile_concessions_20261129"
SS = "CHILE_TGR_PATENTES_MINERAS"
CSV = "D:/CriticalMineralsDB/Chile/Tesoreria_patentes_mineras/tb_patentes_mineras_october_2026_data.csv"
HOLDERS = os.path.join(HERE, "chile_concession_holders_20261129.json")

DDL = """
CREATE TABLE core.chile_mining_concessions (
  row_id             integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  fee_period         integer NOT NULL,     -- PERIODO: the year the fee (patente) is for
  holder_rut         text NOT NULL,        -- company RUT without check digit
  holder_dv          text,
  rol                text,                 -- national concession number (ROL); '000000000' when not yet assigned
  rol_dv             text,
  concession_name    text,
  concession_type    text,                 -- 'exploitation' (form 40) / 'exploration' (form 41)
  location_text      text,                 -- UBICACION as declared
  commune            text,
  commune_code       text,
  region_treasury    text,                 -- Tesorería regional = region
  fee_due_clp        numeric,
  fee_paid_clp       numeric,
  fee_balance_clp    numeric,
  form_date          timestamptz,
  register_date      date                  -- FECHA_EJECUCION of the file
);
CREATE INDEX chile_mining_concessions_rut_idx ON core.chile_mining_concessions (holder_rut, fee_period);
CREATE INDEX chile_mining_concessions_commune_idx ON core.chile_mining_concessions (commune, fee_period);
CREATE TABLE core.chile_concession_holders (
  holder_rut   text PRIMARY KEY,
  holder_dv    text,
  legal_name   text NOT NULL,
  group_name   text,
  company_id   integer REFERENCES core.companies(company_id),
  source_url   text,
  confidence   text                  -- verified / probable (legal name); group attribution is context only
);
COMMENT ON TABLE core.chile_mining_concessions IS 'Chile mining-concession fees (patentes mineras) paid to the Tesorería, company holders only, periods 2021-2026 (Oct 2026 file, CC0). A concession appears once per fee period: count DISTINCT concessions for ONE period. No map geometry, no commodity.';
"""


def env():
    e = {}
    for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
        l = l.strip()
        if l and not l.startswith("#") and "=" in l:
            k, v = l.split("=", 1); e[k.strip()] = v.strip().strip('"').strip("'")
    return e


E = env()
g = psycopg2.connect(host=E["LITHODAT_DB_HOST"], port=E["LITHODAT_DB_PORT"], dbname="interzona_cm", user=E["LITHODAT_DB_USER"],
                     password=E["LITHODAT_DB_PASSWORD"])
c = g.cursor()
c.execute("SET statement_timeout = 0")

if UNDO:
    c.execute("DROP TABLE IF EXISTS core.chile_mining_concessions, core.chile_concession_holders")
    c.execute("DELETE FROM core.data_sources WHERE source_system=%s AND created_by=%s", (SS, TAG))
    g.commit(); print("undone"); sys.exit()


def nz(v):
    if v is None or (isinstance(v, float) and v != v): return None
    s = str(v).replace("\t", " ").replace("\r", " ").replace("\n", " ").replace("\\", "/").strip()
    return s or None


df = pd.read_csv(CSV, dtype=str, keep_default_na=False)
df = df[df.TIPO_PERSONA == "JURIDICA"]
print("company rows:", len(df))
TYPE = {"40": "exploitation", "41": "exploration"}
buf = io.StringIO()
for r in df.itertuples(index=False):
    t = (int(r.PERIODO), nz(r.RUT_TITULAR), nz(r.DV_TITULAR), nz(r.ROL), nz(r.DV_ROL), nz(r.NOMBRE_CONCESION), TYPE.get(r.FORMULARIO),
         nz(r.UBICACION), nz(r.COMUNA), nz(r.ID_COMUNA), nz(r.TESORERIA_REGIONAL), nz(r.VALOR_A_PAGAR_PESOS), nz(r.VALOR_RECAUDADO),
         nz(r.SALDO), nz(r.FECHA_INGRESO_FORM), nz(r.FECHA_EJECUCION)[:10] if nz(r.FECHA_EJECUCION) else None)
    buf.write("\t".join("\\N" if v is None else str(v) for v in t) + "\n")
holders = json.load(open(HOLDERS, encoding="utf-8"))
if DRY:
    print("dry run; holders", len(holders)); sys.exit()
c.execute(DDL)
buf.seek(0)
c.copy_expert("""COPY core.chile_mining_concessions (fee_period, holder_rut, holder_dv, rol, rol_dv, concession_name, concession_type,
                 location_text, commune, commune_code, region_treasury, fee_due_clp, fee_paid_clp, fee_balance_clp, form_date, register_date)
                 FROM STDIN""", buf)
for h in holders:
    c.execute("""INSERT INTO core.chile_concession_holders VALUES (%s,%s,%s,%s,%s,%s,%s)""",
              (h["rut"], h["dv"], h["legal_name"], h["group_name"], h["company_id"], h["source_url"], h["confidence"]))
c.execute("""INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required,
             attribution_text, is_loaded, licence_status, caveats, evidence_location, evidence_date, is_active, created_by, created_date)
             VALUES (%s, 'Tesorería General de la República (Chile), via datos.gob.cl',
             'Nómina de patentes de minas, October 2026 file: company holders only (core.chile_mining_concessions; holder names in core.chile_concession_holders)',
             'CC0 (Creative Commons CCZero)', 'https://datos.gob.cl/dataset/1f5c29dd-e67a-4383-9fbd-4014f418d9a5', false,
             'Source: Tesorería General de la República, Nómina de patentes de minas (datos.gob.cl, CC0).', true,
             'Cleared: CC0 on the datos.gob.cl record; natural persons redacted at source and not loaded',
             'Fee register, not a cadastre map: no geometry or commodity. One row per concession per fee period. Holder names only for the 25 largest holders (checked against SII/CMF mirrors and official filings).',
             %s, '2026-11-29', true, %s, now())""", (SS, CSV, TAG))
c.execute("GRANT SELECT ON core.chile_mining_concessions, core.chile_concession_holders TO cm_app_readonly")
g.commit()
c.execute("""SELECT h.group_name, c.concession_type, count(DISTINCT coalesce(nullif(c.rol,'000000000'), c.concession_name || '|' || c.commune))
             FROM core.chile_mining_concessions c JOIN core.chile_concession_holders h USING (holder_rut)
             WHERE c.fee_period = 2026 GROUP BY 1,2 ORDER BY 3 DESC LIMIT 12""")
for r in c.fetchall(): print(r)
