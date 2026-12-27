"""Library batch 26 Dec 2026 (RAG/Ingest -> RAG/Ingested/library_20261226): one own-words summary, the Namibia strategic and critical raw materials
programme (UNDP-supported advisory publication, 4 Dec 2026; reuse terms not confirmed). The README there lists what was skipped and why.
Usage: python -X utf8 load_library_20261226.py [--dry] | --undo [--dry]
"""
import subprocess, sys
from pathlib import Path
import psycopg2

HERE = Path(__file__).resolve().parent
SUMDIR = "D:/CriticalMineralsDB/Documents/RAG/Ingested/library_20261226/summaries_20261226"
TAG = "claude_ingest_summaries_20261226"
DRY = "--dry" in sys.argv
SUMMARIES = [   # file, title, label, domain, date, url
    ("namibia_srm_crm_programme_2026_summary.txt",
     "Humavindu, M.N. and Goroh, I. (eds), Government of Namibia with UNDP Namibia - Namibia's proposed ten-year critical minerals strategy: Strategic Raw Materials and Critical Raw Materials (SRM/CRM) programme, FY2026/27-FY2035/36 (4 Dec 2026, advisory) - Interzona summary (own words)",
     "Namibia proposed ten-year critical minerals strategy 2026 (SRM/CRM programme, UNDP-supported advisory)", "POLICY", "2026-12-04", "https://www.undp.org/namibia"),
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
