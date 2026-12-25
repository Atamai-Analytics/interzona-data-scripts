"""Library batch 25 Dec 2026 (RAG/Ingest -> RAG/Ingested/library_20261225): two own-words summaries.

  World Bank Group, Metals & Minerals 2026 Implementation Plan (approved 24 Sep 2026) - non-commercial reuse only, so summary only
  Stringfellow & Dobson, LBNL-2001359 (Sep 2020), REE and lithium from geothermal brines - no licence in the file, so summary only
Not loaded: Stone Africa "Beyond the Ore" (doc 1053 already), Stringfellow & Dobson 2021 Stanford workshop paper (earlier version of doc 716),
Aurelan Advisory Mauritania map (watermarked), USGS 5809354ee4b0f497e78f3f02.xml (metadata of a file already used in the USGS facilities load).
Usage: python -X utf8 load_library_20261225.py [--dry] | --undo [--dry]
"""
import subprocess, sys
from pathlib import Path
import psycopg2

HERE = Path(__file__).resolve().parent
SUMDIR = "D:/CriticalMineralsDB/Documents/RAG/Ingested/library_20261225/summaries_20261225"
TAG = "claude_ingest_summaries_20261225"
DRY = "--dry" in sys.argv
SUMMARIES = [   # file, title, label, domain, date, url
    ("world_bank_metals_minerals_implementation_plan_2026_summary.txt",
     "World Bank Group - Metals & Minerals 2026 Implementation Plan: Enabling Industries and Economic Growth (approved 24 Sep 2026) - Interzona summary (own words)",
     "World Bank Group 2026 - Metals and Minerals Implementation Plan", "POLICY", "2026-09-24", "https://www.worldbank.org"),
    ("lbnl_geothermal_brines_ree_lithium_retrospective_2020_summary.txt",
     "Stringfellow and Dobson (Lawrence Berkeley National Laboratory, LBNL-2001359) - Retrospective on DOE-funded studies of rare earth and lithium extraction from geothermal brines (Sep 2020) - Interzona summary (own words)",
     "Stringfellow & Dobson 2020 (LBNL) - rare earths and lithium from geothermal brines, DOE projects", "SUPPLY_CHAIN", "2020-09-23", "https://escholarship.org/uc/item/2j7688zb"),
]


def undo():
    env = {k.strip(): v.strip().strip('"').strip("'") for k, v in (l.split("=", 1) for l in (HERE.parent / ".env").read_text(encoding="utf-8").splitlines()
                                                                     if "=" in l and not l.startswith("#"))}
    g = psycopg2.connect(host=env["LITHODAT_DB_HOST"], port=env["LITHODAT_DB_PORT"], dbname="interzona_cm", user=env["LITHODAT_DB_USER"], password=env["LITHODAT_DB_PASSWORD"])
    c = g.cursor()
    c.execute("DELETE FROM docs.document_chunks WHERE document_id IN (SELECT document_id FROM docs.documents WHERE created_by = %s)", (TAG,))
    c.execute("DELETE FROM docs.documents WHERE created_by = %s", (TAG,)); print("summary docs", c.rowcount)
    g.rollback() if DRY else g.commit()


def load():
    for f, title, label, domain, pdate, url in SUMMARIES:
        cmd = [sys.executable, "-X", "utf8", str(HERE / "load_text_summary.py"), f"{SUMDIR}/{f}", "--title", title, "--label", label, "--by", TAG,
               "--domain", domain, "--pdate", pdate, "--url", url, "--target", "160"] + (["--dry"] if DRY else [])
        r = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True, encoding="utf-8")
        print(f, "->", (r.stdout + r.stderr).strip().splitlines()[-1])


if __name__ == "__main__":
    undo() if "--undo" in sys.argv else load()
